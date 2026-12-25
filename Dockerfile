FROM python:3.12-slim
WORKDIR /app
COPY jarvisbutler ./jarvisbutler
COPY README.md LICENSE ./
ENV JARVISBUTLER_HOST=0.0.0.0 JARVISBUTLER_PORT=8765
EXPOSE 8765
CMD ["python", "-m", "jarvisbutler", "serve"]
