# Backbone Python Voice SDK (1.0 RC)

Use the shared local runtime (not a second loaded model). No Python packages
are required by the client; the runtime itself has separate dependencies.

```python
import os
from backbone_voice import Client
c = Client(os.environ["BACKBONE_WEB_TOKEN"])
print(c.ready())
voices = c.voices()
with open("voice.wav", "wb") as f:
    f.write(c.synthesize("Xin chào Việt Nam!", voices[0]["id"]))
```

Copy backbone_voice.py into the application or import it from this directory.
For documents up to 4800 code points call submit(), poll job_status(), use
job_audio() when done, and cancel() to request cooperative cancellation.
Never hardcode or log tokens. See ../../docs/openapi.json.
