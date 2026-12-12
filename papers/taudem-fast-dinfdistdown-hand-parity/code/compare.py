#!/usr/bin/env python3
"""Independent cell-for-cell comparison of two TauDEM output folders.

Written separately from TauDEM-fast's own parity.py. For each raster pair it
compares raw bits, so -0.0 vs 0.0 and NaN payloads are counted, not hidden.
.dat files are compared byte for byte; the shapefile is compared record by
record (fields and WKB geometry) through OGR.

Usage: compare.py REF_DIR CAND_DIR [--json OUT.json]
Exit 0 only when every output is EXACT or differs only in signed zeros in sd8.
"""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np
from osgeo import gdal, ogr

gdal.UseExceptions()
RASTERS = ["fel", "p", "sd8", "ad8", "src", "ord", "w", "ang", "slp", "sca"]
DATS = ["tree.dat", "coord.dat"]


def read(path):
    ds = gdal.Open(str(path))
    b = ds.GetRasterBand(1)
    return (b.ReadAsArray(), b.GetNoDataValue(), ds.GetGeoTransform(),
            ds.RasterXSize, ds.RasterYSize, gdal.GetDataTypeName(b.DataType),
            ds.GetSpatialRef())


def nodata_mask(a, nd):
    if nd is None:
        return np.zeros(a.shape, bool)
    if np.issubdtype(a.dtype, np.floating):
        return np.isnan(a) if np.isnan(nd) else (a == a.dtype.type(nd))
    return a == nd


def compare_raster(r, c):
    ar, ndr, gtr, wr, hr, tr, sr = read(r)
    ac, ndc, gtc, wc, hc, tc, sc = read(c)
    out = {"shape_ref": [hr, wr], "shape_cand": [hc, wc], "dtype_ref": tr,
           "dtype_cand": tc, "nodata_ref": ndr, "nodata_cand": ndc,
           "geotransform_equal": gtr == gtc,
           "crs_equal": bool(sr.IsSame(sc)) if sr and sc else sr is sc}
    if (hr, wr) != (hc, wc) or tr != tc:
        out["status"] = "FAIL"; out["detail"] = "shape or dtype differs"; return out
    mr, mc = nodata_mask(ar, ndr), nodata_mask(ac, ndc)
    one_side = mr ^ mc
    both = ~mr & ~mc
    bits_r = ar.view(np.uint8).reshape(ar.shape + (-1,))
    bits_c = ac.view(np.uint8).reshape(ac.shape + (-1,))
    bitdiff = np.any(bits_r != bits_c, axis=-1) & both
    valdiff = (ar != ac) & both
    if np.issubdtype(ar.dtype, np.floating):
        valdiff &= ~(np.isnan(ar) & np.isnan(ac))
    signed_zero = bitdiff & ~valdiff & (ar == 0) & (ac == 0)
    out.update(valid_cells=int(both.sum()), nodata_mask_mismatch=int(one_side.sum()),
               bit_diff_cells=int(bitdiff.sum()), value_diff_cells=int(valdiff.sum()),
               signed_zero_cells=int(signed_zero.sum()),
               other_bitonly_cells=int((bitdiff & ~valdiff & ~signed_zero).sum()))
    if valdiff.any():
        d = np.abs(ar.astype(np.float64) - ac.astype(np.float64))
        d[~valdiff] = -1
        i = np.unravel_index(int(np.argmax(d)), d.shape)
        out.update(max_abs_diff=float(d[i]), worst_row=int(i[0]), worst_col=int(i[1]),
                   worst_ref=float(ar[i]), worst_cand=float(ac[i]))
    if one_side.any():
        i = np.argwhere(one_side)[0]
        out["first_mask_mismatch"] = [int(i[0]), int(i[1])]
    if out["value_diff_cells"] or out["nodata_mask_mismatch"] or out["other_bitonly_cells"]:
        out["status"] = "FAIL"
    elif out["signed_zero_cells"]:
        out["status"] = "SIGNED_ZERO_ONLY"
    else:
        out["status"] = "EXACT"
    if not (out["geotransform_equal"] and out["crs_equal"]) and out["status"] == "EXACT":
        out["status"] = "EXACT_SAMPLES_GEOREF_DIFF"
    return out


def compare_bytes(r, c):
    hr = hashlib.sha256(r.read_bytes()).hexdigest()
    hc = hashlib.sha256(c.read_bytes()).hexdigest()
    return {"status": "EXACT" if hr == hc else "FAIL", "sha256_ref": hr, "sha256_cand": hc,
            "lines_ref": r.read_bytes().count(b"\n"), "lines_cand": c.read_bytes().count(b"\n")}


def shp_records(p):
    ds = ogr.Open(str(p)); lyr = ds.GetLayer(0); d = lyr.GetLayerDefn()
    fields = [(d.GetFieldDefn(i).GetName(), d.GetFieldDefn(i).GetTypeName(),
               d.GetFieldDefn(i).GetWidth(), d.GetFieldDefn(i).GetPrecision())
              for i in range(d.GetFieldCount())]
    recs = []
    for f in lyr:
        g = f.GetGeometryRef()
        recs.append((tuple(f.GetField(i) for i in range(d.GetFieldCount())),
                     bytes(g.ExportToWkb()) if g else b""))
    return fields, recs


def compare_shp(r, c):
    fr, rr = shp_records(r); fc, rc = shp_records(c)
    out = {"links_ref": len(rr), "links_cand": len(rc), "fields_equal": fr == fc}
    attr = sum(1 for a, b in zip(rr, rc) if a[0] != b[0])
    geom = sum(1 for a, b in zip(rr, rc) if a[1] != b[1])
    out.update(attr_diff_records=attr, geom_diff_records=geom)
    if attr:
        i = next(k for k, (a, b) in enumerate(zip(rr, rc)) if a[0] != b[0])
        out["first_attr_diff"] = {"record": i, "ref": list(rr[i][0]), "cand": list(rc[i][0])}
    ok = fr == fc and len(rr) == len(rc) and not attr and not geom
    out["status"] = "EXACT" if ok else "FAIL"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ref"); ap.add_argument("cand"); ap.add_argument("--json")
    a = ap.parse_args()
    R, C = Path(a.ref), Path(a.cand)
    res = {}
    for n in RASTERS:
        r, c = R / f"{n}.tif", C / f"{n}.tif"
        res[n] = compare_raster(r, c) if r.exists() and c.exists() else {"status": "MISSING"}
    for n in DATS:
        r, c = R / n, C / n
        res[n] = compare_bytes(r, c) if r.exists() and c.exists() else {"status": "MISSING"}
    r, c = R / "net.shp", C / "net.shp"
    res["net.shp"] = compare_shp(r, c) if r.exists() and c.exists() else {"status": "MISSING"}
    for k, v in res.items():
        extra = ""
        if "value_diff_cells" in v:
            extra = (f"valid={v['valid_cells']} mask_mismatch={v['nodata_mask_mismatch']} "
                     f"value_diff={v['value_diff_cells']} signed_zero={v['signed_zero_cells']}")
            if "max_abs_diff" in v:
                extra += f" max={v['max_abs_diff']:.3g} at r{v['worst_row']} c{v['worst_col']}"
        elif "links_ref" in v:
            extra = f"links {v['links_ref']}/{v['links_cand']} attr_diff={v['attr_diff_records']} geom_diff={v['geom_diff_records']}"
        print(f"{k:10s} {v['status']:24s} {extra}")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1, default=str))
    bad = [k for k, v in res.items()
           if v["status"] not in ("EXACT", "EXACT_SAMPLES_GEOREF_DIFF")
           and not (k == "sd8" and v["status"] == "SIGNED_ZERO_ONLY")]
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
