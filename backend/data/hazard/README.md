# JRC river flood hazard extracts

Contains modified Copernicus Emergency Management Service information (2026). Source: Baugh et al., Global River Flood Hazard Maps v2.1.2, Joint Research Centre.

The PNGs are spatial crops of the classified RP100 GeoTIFFs listed in `manifest.json`. No resampling was performed. Each raster is WGS84 and the manifest records its exact pixel bounds as west, south, east, north. Values 1–4 are JRC depth classes and 255 is NoData. Only the listed regions are bundled. Point and grid sampling use the selected coordinates and never use city names. A grid sample count is descriptive and is not an area percentage or a calibrated risk score. The 100-year scenario represents long-term modelled riverine hazard, not an observed event.

[Original files and version documentation](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CEMS-GLOFAS/flood_hazard/) · [JRC source catalog](https://data.jrc.ec.europa.eu/collection/id-0054) · [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/)
