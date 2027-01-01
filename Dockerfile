FROM python:3.15-slim
WORKDIR /app
COPY optimizer.py rates.csv ./
USER 65534
ENTRYPOINT ["python","-B","optimizer.py"]
