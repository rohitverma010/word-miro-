# QuickBooks Payment Workflow to Miro

Production-ready Python application that reads `input/HowTo_Documentation.docx`, extracts text and screenshots, writes `output/workflow.json`, and creates a Miro board named `QuickBooks Payment Workflow`.

## Setup

1. Create `D:\miro flow.env`:

```env
MIRO_TOKEN=YOUR_MIRO_TOKEN
OPENAI_API_KEY=YOUR_OPENAI_API_KEY
PUBLIC_IMAGE_BASE_URL=https://your-public-host.example.com/images
MIRO_BOARD_NAME=QuickBooks Payment Workflow
```

2. Install dependencies:

```powershell
cd "D:\miro flow"
python -m pip install -r requirements.txt
```

3. Run:

```powershell
python main.py
```

## Notes

- Extracted screenshots are saved in `D:\miro flow\images`.
- The workflow JSON is saved to `D:\miro flow\output\workflow.json`.
- Miro requires image URLs that are publicly reachable. Set `PUBLIC_IMAGE_BASE_URL` to a URL that exposes the files in `D:\miro flow\images`. If it is blank, the board is still created with sticky notes and local screenshot references.
- Logs are written to `D:\miro flow\app.log` and the console.
