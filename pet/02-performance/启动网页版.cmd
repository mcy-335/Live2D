@echo off
cd /d "%~dp0"
if exist ".gpt_sovits\venv\Scripts\python.exe" start "" /b /D "%~dp0.gpt_sovits\GPT-SoVITS-main" "%~dp0.gpt_sovits\venv\Scripts\python.exe" "api_v2.py" -a 127.0.0.1 -p 9880 -c "GPT_SoVITS\configs\tts_infer_pet.yaml"
python backend\server.py --open
