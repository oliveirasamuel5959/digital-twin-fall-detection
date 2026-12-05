FROM python:3.13-slim

WORKDIR /app

# Install dependencies from pyproject.toml alone first, so a code change reuses this layer
# instead of reinstalling everything (TensorFlow is about 600 MB).
# INSTALL_EXTRAS=lstm adds TensorFlow for the real (LSTM) detector; only the worker needs it.
ARG INSTALL_EXTRAS=""
COPY pyproject.toml ./
RUN python -c "import os, tomllib; \
p = tomllib.load(open('pyproject.toml', 'rb'))['project']; \
extras = [e for e in os.environ.get('INSTALL_EXTRAS', '').split(',') if e]; \
deps = p['dependencies'] + [d for e in extras for d in p['optional-dependencies'][e]]; \
open('/tmp/requirements.txt', 'w').write('\n'.join(deps))" \
    && pip install --no-cache-dir -r /tmp/requirements.txt

COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
RUN pip install --no-cache-dir --no-deps .
