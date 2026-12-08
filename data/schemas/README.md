The pydantic v2 models that validate `data/processed/*` live in `src/alm_ftp/schemas.py` (so the
package can import them). The `*.schema.json` files here are their exported JSON Schemas.
See docs/DECISIONS.md D-02.
