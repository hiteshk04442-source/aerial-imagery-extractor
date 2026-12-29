from pathlib import Path
from io import BytesIO
from urllib.parse import urlparse
import ipaddress, socket, uuid
import requests
import rasterio
from rasterio.warp import transform_bounds, reproject, Resampling
from rasterio.transform import from_bounds
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from PIL import Image
import numpy as np

ROOT = Path(__file__).resolve().parent
UPLOADS = ROOT / 'uploads'
UPLOADS.mkdir(exist_ok=True)
app = FastAPI(title='Aerial Imagery Extractor MVP')
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
FILES = {}

@app.get('/')
def home():
    return FileResponse(ROOT / 'static' / 'index.html')

@app.post('/api/upload')
async def upload(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(('.tif', '.tiff')):
        raise HTTPException(400, 'Upload a GeoTIFF (.tif or .tiff).')
    fid = uuid.uuid4().hex
    path = UPLOADS / (fid + '.tif')
    size = 0
    try:
        with path.open('wb') as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > 500 * 1024 * 1024:
                    raise HTTPException(413, 'File exceeds 500 MB limit.')
                out.write(chunk)
        with rasterio.open(path) as src:
            if not src.crs:
                raise HTTPException(400, 'GeoTIFF must have a coordinate reference system.')
            bbox = transform_bounds(src.crs, 'EPSG:4326', *src.bounds)
        FILES[fid] = path
        return {'id': fid, 'bounds': bbox, 'name': file.filename}
    except Exception:
        path.unlink(missing_ok=True)
        raise

class Export(BaseModel):
    source: str
    bbox: list[float]
    width: int = Field(ge=64, le=12000)
    height: int = Field(ge=64, le=12000)
    format: str = 'png'
    file_id: str | None = None
    wms_url: str | None = None
    wms_layer: str | None = None
    labels: bool = False

def safe_url(url):
    p = urlparse(url)
    if p.scheme != 'https' or not p.hostname:
        raise HTTPException(400, 'Only public HTTPS WMS services are allowed.')
    try:
        ips = socket.getaddrinfo(p.hostname, None)
        if any(not ipaddress.ip_address(i[4][0]).is_global for i in ips):
            raise HTTPException(400, 'Private/internal service addresses are blocked.')
    except socket.gaierror:
        raise HTTPException(400, 'Cannot resolve WMS host.')
    return url

@app.post('/api/export')
def export(req: Export):
    if len(req.bbox) != 4:
        raise HTTPException(400, 'Invalid bounding box.')
    west, south, east, north = req.bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise HTTPException(400, 'Invalid geographical extent.')
    if req.width * req.height > 60_000_000:
        raise HTTPException(400, 'Maximum export is 60 megapixels for this MVP.')
    if req.format not in ('png', 'jpg'):
        raise HTTPException(400, 'Use PNG or JPG.')
    if req.source == 'geotiff':
        path = FILES.get(req.file_id)
        if not path:
            raise HTTPException(404, 'Upload a GeoTIFF first.')
        with rasterio.open(path) as src:
            arr = np.zeros((3, req.height, req.width), dtype=np.uint8)
            dest_transform = from_bounds(west, south, east, north, req.width, req.height)
            for c in range(3):
                band = min(c + 1, src.count)
                reproject(source=rasterio.band(src, band), destination=arr[c], src_transform=src.transform,
                          src_crs=src.crs, dst_transform=dest_transform, dst_crs='EPSG:4326',
                          resampling=Resampling.bilinear)
            img = Image.fromarray(np.moveaxis(arr, 0, 2), 'RGB')
    elif req.source == 'wms':
        if not req.wms_url or not req.wms_layer:
            raise HTTPException(400, 'WMS URL and layer name are required.')
        url = safe_url(req.wms_url)
        params = {'SERVICE':'WMS','VERSION':'1.1.1','REQUEST':'GetMap', 'LAYERS':req.wms_layer,
                  'STYLES':'','FORMAT':'image/png','TRANSPARENT':'FALSE','SRS':'EPSG:4326',
                  'BBOX':','.join(map(str, req.bbox)), 'WIDTH':req.width,'HEIGHT':req.height}
        try:
            response = requests.get(url, params=params, timeout=45, allow_redirects=False)
            response.raise_for_status()
            if 'image/' not in response.headers.get('content-type', '') or len(response.content) > 120_000_000:
                raise ValueError('WMS did not return a supported image.')
            img = Image.open(BytesIO(response.content)).convert('RGB')
        except (requests.RequestException, ValueError, OSError) as e:
            raise HTTPException(502, f'WMS export failed: {e}')
    else:
        raise HTTPException(400, 'Select an uploaded GeoTIFF or WMS service for export.')
    output = BytesIO()
    img.save(output, format='JPEG' if req.format == 'jpg' else 'PNG', quality=95)
    return Response(output.getvalue(), media_type='image/jpeg' if req.format == 'jpg' else 'image/png',
                    headers={'Content-Disposition': f'attachment; filename="aerial_export.{req.format}"'})
