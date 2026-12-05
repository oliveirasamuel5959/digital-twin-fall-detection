# Avatar bridge (spec/07): builds the frontend, then serves it with the Python bridge.
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml ./
RUN python -c "import tomllib; \
p = tomllib.load(open('pyproject.toml', 'rb'))['project']; \
open('/tmp/requirements.txt', 'w').write('\n'.join(p['dependencies'] + p['optional-dependencies']['bridge']))" \
    && pip install --no-cache-dir -r /tmp/requirements.txt
COPY src ./src
RUN pip install --no-cache-dir --no-deps .
COPY --from=frontend /frontend/dist ./frontend/dist
EXPOSE 8090
CMD ["digitaltwin-bridge"]
