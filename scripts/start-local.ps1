$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
# AI features need GROQ_API_KEY in the environment (for example: $env:GROQ_API_KEY = '<your key>').
if (-not $env:GROQ_API_KEY -and -not $env:HOSTED_LLM_API_KEY) { Write-Warning 'GROQ_API_KEY is not set: reviews run rules-only and the assistant is off.' }
if (Test-Path '.venv312/Scripts/python.exe') { $taskPython = '.venv312/Scripts/python.exe' }
elseif (Test-Path '.venv/Scripts/python.exe') { $taskPython = '.venv/Scripts/python.exe' }
else { $taskPython = 'python' }
& $taskPython -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8080 --no-access-log
