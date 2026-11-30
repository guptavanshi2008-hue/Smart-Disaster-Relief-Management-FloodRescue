# OpenStreetMap fallback extracts

[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The data is available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).

These files contain selected waterways, place points and hospital/shelter points from dated OpenStreetMap data. Most come from Geofabrik Eastern, Northern, Central and Western Zone shapefiles. The Greater Noida file is a bounded Overpass export that also includes the stormwater queries supported by the live integration. Each JSON file records its archive URL, server-reported modification time and geographic coverage rectangle. The downloads used only the relevant archive members, with their checksums verified. The date is the archive modification time or the Overpass database timestamp. The extracts do not contain live river levels, drainage capacity or the full stormwater point tagging available through Overpass.

| File | Coverage | Source |
| --- | --- | --- |
| `kolkata-osm.json` | Kolkata area | [Eastern Zone](https://download.geofabrik.de/asia/india/eastern-zone/) |
| `delhi-osm.json` | Delhi area | [Northern Zone](https://download.geofabrik.de/asia/india/northern-zone/) |
| `uttarakhand-osm.json` | Haridwar, Rishikesh and Dehradun area | [Central Zone](https://download.geofabrik.de/asia/india/central-zone/) |
| `greater-noida-osm.json` | Greater Noida area | [OpenStreetMap France Overpass](https://wiki.openstreetmap.org/wiki/Servers/overpass.openstreetmap.fr) |
| `mumbai-osm.json` | Mumbai area | [Western Zone](https://download.geofabrik.de/asia/india/western-zone/) |

FastAPI checks live Overpass and cached geographic data first. An extract qualifies only when the buffered analysis area fits inside its coverage rectangle. The wider river lookup uses the extract only when that larger search fits. Distances, features inside the radius and susceptibility are computed for each request.
