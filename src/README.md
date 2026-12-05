# Platform sources

`tb331fcPkg/` is the Lenovo TB331FC platform package from the Mu-Silicium tree used
for the UEFI bring-up: package description and build rules (`tb331fc.dsc`,
`tb331fc.fdf`, `tb331fc.dec`), `DeviceBuild.py`, the APRIORI/DXE/RAW include lists and
the two platform libraries (`ConfigurationMapLib`, `MemoryMapLib`).

Driver sources that live in this package are published under
`docs/analysis/otg-driver/` and `docs/analysis/otg-driver/patch/tree/`.

No Qualcomm or OEM firmware blobs are redistributed here; the package contains only
our own source and build description.
