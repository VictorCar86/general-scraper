FROM python:3.13-slim

WORKDIR /app

COPY pyproject.toml .
RUN python -c "import tomllib, subprocess, sys; \
    deps = tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']; \
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--no-cache-dir'] + deps)"

COPY app/ app/
COPY main.py ./

ENV PORT=8013

EXPOSE 8013

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
