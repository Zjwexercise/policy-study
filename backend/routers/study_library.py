import json
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from routers.auth import get_current_user_from_header

router = APIRouter(prefix='/api/study-library', tags=['study-library'])
LIBRARY_DIR = Path(__file__).resolve().parent.parent / 'study_library'
PRIVATE_HEADERS = {'Cache-Control': 'private, no-store', 'Vary': 'Authorization'}


def read_catalog():
    try:
        return json.loads((LIBRARY_DIR / 'catalog.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise HTTPException(status_code=503, detail='资料库尚未准备好，请稍后重试')


def source_meta(source_id):
    source = next((s for s in read_catalog()['sources'] if s['id'] == source_id), None)
    if not source:
        raise HTTPException(status_code=404, detail='未找到资料')
    return source


@router.get('')
def list_materials(user=Depends(get_current_user_from_header)):
    return JSONResponse(read_catalog(), headers=PRIVATE_HEADERS)


@router.get('/{source_id}/units')
def material_units(source_id: str, user=Depends(get_current_user_from_header)):
    source_meta(source_id)
    path = LIBRARY_DIR / 'units' / f'{source_id}.json'
    try:
        return JSONResponse(json.loads(path.read_text(encoding='utf-8')), headers=PRIVATE_HEADERS)
    except (OSError, ValueError):
        raise HTTPException(status_code=503, detail='本份资料的识别内容暂不可用，请打开原PDF核对')


@router.get('/{source_id}/pdf')
def material_pdf(source_id: str, user=Depends(get_current_user_from_header)):
    source = source_meta(source_id)
    path = LIBRARY_DIR / 'pdfs' / f'{source_id}.pdf'
    if not path.is_file():
        raise HTTPException(status_code=404, detail='原PDF暂不可用')
    return FileResponse(path, media_type='application/pdf', headers=PRIVATE_HEADERS)
