# FastAPI Example

The example app demonstrates how to reject incoming data at the API boundary.

```bash
uvicorn examples.fastapi_app:app --reload
```

Requests receive an HTTP 422 response when they fail the declared policy, when their stored score does not follow from their evidence under the default profile, or when the submitted value does not match the metadata's trace hash.
