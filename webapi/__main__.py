import os

import uvicorn

if __name__ == "__main__":
    # 기본 8900. 공개용 사본은 WEBAPI_PORT=8901로 따로 켠다 (scripts/start_public.ps1)
    uvicorn.run("webapi.app:app", host="127.0.0.1", port=int(os.environ.get("WEBAPI_PORT", "8900")), reload=False)
