# Purchase Order Document Builder

This program:

1. takes a PDF purchase order
2. extracts the information
3. lets the user review and edit it
4. creates:
   - `TAX_Invoice.docx`
   - `TAX_Invoice.pdf`
   - `Delivery_Note.docx`
   - `Delivery_Note.pdf`

The files are saved automatically into:

```text
system/<company_name>/<purchase_order_number>/
```

Metadata is also saved into a small local database.

This guide is written for someone who does not know coding.

## Before You Start

This project is made for **Windows**.

You need these installed on your computer:

1. **Miniconda** or **Anaconda**
   - This is used to install Python and manage the project environment.
2. **Microsoft Word**
   - The app uses Word to create PDF files from the generated DOCX files.
3. **Tesseract OCR**
   - The app uses OCR to read text from images inside PDFs.

## Step 1. Install Miniconda

If Python or Conda is not installed:

1. Download and install **Miniconda** for Windows.
2. During installation, keep the default options.
3. After installation, open a new **PowerShell** window.

To check if Conda is installed, run:

```powershell
conda --version
```

If you see a version number, it is installed correctly.

## Step 2. Install Microsoft Word

Make sure Microsoft Word is installed on the same computer.

Why:
- the program creates Word files first
- then it uses Word to convert them to PDF

If Word is not installed, DOCX generation will still work, but PDF export may fail.

## Step 3. Install Tesseract OCR

Install **Tesseract OCR** on Windows.

After installation, open PowerShell and test:

```powershell
tesseract --version
```

If you see a version number, it is installed correctly.

If it does not work, close PowerShell, open it again, and test once more.

## Step 4. Download or Copy This Project Folder

Put the project folder somewhere easy to find, for example:

```text
C:\Users\YourName\Desktop\hussein_project
```

## Step 5. Open PowerShell in the Project Folder

Open PowerShell and move to the project folder:

```powershell
cd C:\Users\user\Desktop\hussein_project
```

Change the path above if your folder is somewhere else.

## Step 6. Create the Python Environment

Create a clean environment named `hussein` with Python 3.12:

```powershell
conda create -n hussein python=3.12 -y
```

## Step 7. Activate the Environment

Activate it:

```powershell
conda activate hussein
```

If that command does not work, run this once:

```powershell
conda init powershell
```

Then close PowerShell, open it again, go back to the project folder, and run:

```powershell
conda activate hussein
```

## Step 8. Install the Project Requirements

With the `hussein` environment activated, run:

```powershell
pip install -r requirements.txt
```

This installs everything the app needs.

## Step 9. Check the OCR Path in `config.yaml`

Open the file:

```text
config.yaml
```

Make sure this part points to your real Tesseract installation:

```yaml
ocr:
  enabled: true
  engine: "pytesseract"
  tesseract_cmd: "C:/Users/user/AppData/Local/Programs/Tesseract-OCR/tesseract.exe"
```

If your Tesseract is installed somewhere else, change only the `tesseract_cmd` path.

## Step 10. Optional Settings in `config.yaml`

You can also edit:

- where files are saved
- your company details
- payment terms
- document prefix

Important fields are in:

- `storage.base_output_dir`
- `documents.company_display_name`
- `documents.current_company`

## Step 11. Start the App

With the environment activated, run:

```powershell
python -m streamlit run app.py
```

Or use:

```powershell
.\launch_app.bat
```

## Step 12. Open the App in the Browser

After starting, Streamlit usually shows a local address such as:

```text
http://localhost:8501
```

Open that in your browser if it does not open automatically.

## Step 13. Use the App

The normal user only needs to do this:

1. Upload a PDF.
2. Review the extracted information.
3. Fix anything if needed.
4. Click `Generate and Save Documents`.

The files will be saved automatically into the configured folder.

## If You Close the App Later

Next time, the short version is:

```powershell
cd C:\Users\user\Desktop\hussein_project
conda activate hussein
python -m streamlit run app.py
```

## If Something Does Not Work

### Conda is not recognized

Run:

```powershell
conda init powershell
```

Then close and reopen PowerShell.

### Tesseract is not recognized

Run:

```powershell
tesseract --version
```

If it fails:

1. close PowerShell
2. open it again
3. test again
4. if needed, update the Tesseract path in `config.yaml`

### `ModuleNotFoundError`

Run again:

```powershell
conda activate hussein
pip install -r requirements.txt
```

### PDF files are not created

Make sure Microsoft Word is installed on the machine.

## Notes

- The parser supports different PDF layouts, but the review step is still important.
- OCR is used for image-based content inside PDFs.
- Generated files and metadata stay on your machine.
