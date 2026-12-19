# Fix Kaleido Chrome Error on GCP Server

> **Historical plan**, written when this fix was first implemented. The
> Dockerfile change it proposes landed; see it for the current approach
> (`plotly_get_chrome` run as the non-root runtime user, gated at build time
> by `scripts/verify_kaleido.py`). Kept for the explanation of *why*. The
> version note in step 2 below is stale — see `requirements.txt` for the
> current reasoning on the `kaleido` pin.

The error `Chart error: Kaleido requires Google Chrome to be installed` occurs because recent versions of Kaleido (v1.0.0+) no longer bundle a Chromium browser. They instead rely on a system-installed version of Chrome or Chromium.

In a Docker environment (like the one defined in the project), we need to install the necessary system libraries and then use the `plotly_get_chrome` command to fetch a compatible browser binary.

## Objective
- Fix the Kaleido rendering error by ensuring a headless Chrome/Chromium is available in the Docker container.

## Key Files & Context
- `Dockerfile`: Needs to be updated to install dependencies and Chrome.
- `requirements.txt`: Currently allows `kaleido>=0.2.1`, which resolves to `1.2.0` (missing bundled Chrome).

## Implementation Steps

1. **Update `Dockerfile`**:
   - Add the required system libraries for Chromium to the `apt-get install` step.
   - Add a step to run `plotly_get_chrome` after installing requirements.

2. **Alternative (Optional)**:
   - If a full Chrome installation is too heavy, one could pin `kaleido==0.2.1` in `requirements.txt` as it was the last version to bundle the browser. However, for a modern setup with `plotly 6.x`, the `Dockerfile` fix is more robust.

## Proposed Changes

### 1. Update `Dockerfile`

Update the `RUN apt-get update && apt-get install -y` section to include:
- `libnss3`
- `libatk-bridge2.0-0`
- `libcups2`
- `libxcomposite1`
- `libxdamage1`
- `libxfixes3`
- `libxrandr2`
- `libgbm1`
- `libxkbcommon0`
- `libpango-1.0-0`
- `libcairo2`
- `libasound2`
- `libpangocairo-1.0-0`
- `libxshmfence1`
- `libx11-xcb1`
- `xvfb` (often helpful for headless environments)

And add `RUN plotly_get_chrome` after the `pip install` step.

### 2. Update `requirements.txt` (Optional but recommended for stability)
Pin `kaleido` to a specific version if preferred, but not strictly necessary with the `Dockerfile` fix.

## Verification & Testing
1. **Rebuild the Docker image**:
   ```bash
   docker build -t market-tracker .
   ```
2. **Run a test script** inside the container to verify chart generation:
   ```bash
   docker run --rm market-tracker python3 -c "import plotly.graph_objects as go; fig = go.Figure(data=[go.Scatter(y=[2, 1, 3])]); fig.write_image('test.png')"
   ```
   If no error occurs, the fix is successful.
