@echo off
cd /d "%~dp0"
python -m unittest -v test_backend test_release_model test_user_tools
pause
