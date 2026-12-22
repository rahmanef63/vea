# Hosts the file-making MCP server. See docs/make.md.
FROM python:3.12-alpine
WORKDIR /app
COPY . .
USER 65534:65534
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8787
ENTRYPOINT ["python3", "vea.py", "serve", "--host", "0.0.0.0"]
