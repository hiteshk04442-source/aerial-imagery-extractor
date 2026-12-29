# Aerial Imagery Extractor - Milestone 1

A runnable **local web application MVP** for selecting an aerial area and exporting imagery from an uploaded GeoTIFF or a public HTTPS WMS service.

## Run

Requires Python 3.10+ and internet access for the map preview libraries and tiles.

```bash
cd aerial_extractor
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload
```

Open http://127.0.0.1:8000 in a browser.

## Workflow
1. Upload a georeferenced GeoTIFF (up to 500 MB) **or** enter a public HTTPS WMS endpoint and exact layer name.
2. Pan/zoom and click **Draw rectangle**, then drag on the map.
3. Set width/height and PNG/JPG format, then click **Export selected area**.
4. Toggle **Show road labels in preview** independently. Export does not include the preview labels.

## Scope and limitations
- The Esri imagery map is for interactive **preview only**; this app does not download or bulk-export those tiles. Check provider terms before any production use.
- Actual exports come only from user-supplied GeoTIFF or a WMS service that permits image export. WMS servers may impose stricter dimensions or permissions.
- Only WMS 1.1.1 (EPSG:4326) and GeoTIFF are supported in this MVP. WMTS, ArcGIS ImageServer, historical imagery, Google Earth integration, batch export, team authentication, and cloud deployment remain future work.
- WMS URLs are server-fetched; only HTTPS publicly routable hosts are accepted. Production deployment must additionally enforce authentication, host allowlists, DNS rebinding defenses, rate limits, storage limits, virus scanning, quotas, and worker jobs.
- Uploads are stored locally and are not auto-deleted. This is a prototype, **not a secure multi-user production deployment**.
- Export dimensions max 12,000 per side and 60 megapixels total. Resolution cannot exceed native source detail.
- Source attribution and usage rights must be respected. Google Earth historical imagery is not automatically extracted.
