# Third-party models, data and software

Squall's own code is MIT (LICENSE). It downloads and uses the following, each under its own terms.
None of these files are stored in this repository.

| Item | Source | Licence | How Squall uses it |
|---|---|---|---|
| Pangu-Weather 24 h model weights (Bi et al., Huawei Cloud) | ONNX copy at get.ecmwf.int (ai-models test data); original github.com/198808xc/Pangu-Weather | CC BY-NC-SA 4.0 | the forecast model; non-commercial use only |
| FuXi model weights (Chen et al., Fudan University) | huggingface.co/NickGeneva/earth_ai (fuxi/), original github.com/tpys/FuXi | CC BY-NC-SA 4.0 | 24 h rain forecast, days 1-5 |
| ECMWF open data (HRES, ENS) | data.ecmwf.int, mirrored on Google Cloud, AWS and Azure | CC BY 4.0, (c) ECMWF | starting states, perturbations, analyses used as truth, ECMWF forecasts compared against |
| GeoNames cities15000 | download.geonames.org | CC BY 4.0 | town names and positions |
| earth2studio (NVIDIA) | github.com/NVIDIA/earth2studio | Apache-2.0 | runs FuXi |
| onnxruntime (Microsoft) | github.com/microsoft/onnxruntime | MIT | runs Pangu-Weather on the GPU |
| ecCodes, ecmwf-opendata (ECMWF) | github.com/ecmwf | Apache-2.0 | GRIB reading, downloads |
| Leaflet | leafletjs.com | BSD-2-Clause | map on the page |
| CARTO basemaps, OpenStreetMap data | carto.com, openstreetmap.org | CARTO terms; ODbL | background map tiles on the page |

Forecasts on the page are a research demonstration, not an official warning service. For warnings use your
national weather service.
