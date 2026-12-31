#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created : 24 Sept 2026
Revised:  15 Dec 2026
Authors : bruce-vdb, claude-opus-5-5

-------------------------------------------------
A_tmplt_AnalysisQuery_anthropic_v4.0.py
-------------------------------------------------
  * Send one or more files of ANY permitted type for analysis to Claude
  * Stream the reply, then split it into
      a) a NOTES file (.txt) holding comments, notes and run information
         only, and
      b) one SEPARATE FILE per script / document Claude writes
         (.py, .tex, .sh, .json, .md, ...)
  * Save any files Claude generates in its sandbox
  * Put ALL outputs in  /home/bruce-vdb/Desktop/Outputs_AnalysisQuery_anthropic/
  * Clean up (remove from storage) the uploaded files
  * Record the message ID (msg_...) of each pass and the run time in the
    HEADER of the notes file
  * Report clearly when the API's safety system refuses the request


---------------------------------------------------------------------------
QUICK START
---------------------------------------------------------------------------
  1. Check packages installed in venv (ai-apis) and perform updates

<<< bash
    cd ~/spyder-6/envs && source ./ai-apis/bin/activate && 
    pip list &&
    
    python3 -m pip install --upgrade pip &&
    pip install --upgrade anthropic && 
    deactivate

>>>
  
  2. Set your API key as ENV VARAIBLE (once)
  3. Edit SECTION 1 below (files, prompt)
  
  4. Run file (runs in Spyder within virtual environment, ai-apis)
      * To run file w/o CLI toggles
          a) Clic on the green Run file icon in Toolbar or press F5

      * To run file w/ CLI toggles
          a) place copy of .py script on Desktop
          b) run file using IPython interpreter
runfile('/home/bruce-vdb/Desktop/A_Template_AnalysisQuery_anthropic_v3.7.py', args='--dry-run')

  Command-line examples (CLI files replace INPUT_FILES for that run):
     ./A_Template_...py report.pdf notes.txt -p "Summarize these files"
     ./A_Template_...py photo.png diagram.webp -p "Describe these images"
     ./A_Template_...py -c sales.xlsx budget.docx -p "Compare the totals"
     ./A_Template_...py data.csv -c data.csv -p "..."   # same file, both routes
     ./A_Template_...py script.py --prompt-file my_prompt.txt --overwrite
     ./A_Template_...py script.py --out-dir ~/Desktop/OtherFolder
     ./A_Template_...py script.py --keep-raw  # also keep the unsplit reply
     ./A_Template_...py --dry-run            # show routing, upload nothing
     ./A_Template_...py --list-types         # list supported extensions
     ./A_Template_...py --purge-all          # delete ALL workspace files
     ./A_Template_...py --help
     
 

---------------------------------------------------------------------------
HOW FILES ARE SENT TO CLAUDE  (chosen automatically from the extension)
---------------------------------------------------------------------------
  route       content block      file types
  ---------   ----------------   -------------------------------------------
  document    document           .pdf  and plain-text / source-code files
                                 (.txt .md .csv .py .json .html .sql ...)
  image       image              .jpg .jpeg .png .gif .webp
  container   container_upload   ANY other file (.xlsx .docx .pptx .zip
                                 .parquet .sqlite .bmp .tiff ...).  Claude
                                 opens these with Python in a sandbox; the
                                 code-execution tool is enabled automatically.        


---------------------------------------------------------------------------
WHERE THE OUTPUTS GO
---------------------------------------------------------------------------
  Folder: OUTPUT_DIR  (default ~/Desktop/Outputs_AnalysisQuery_anthropic,
          created automatically; override with --out-dir)

  QueryResponse_Anthropic.txt   NOTES file: a header per run (time, RUNTIME,
                                status, message IDs, inputs, outputs)
                                followed by Claude's prose only.  Each code
                                block that was moved out is replaced by
                                    [File saved: name.ext (N lines)]
  <name>.py / .tex / .sh / ...  one file per complete script / document.
                                Claude is asked to tag each one as
                                    ```python file=name.py
                                Untagged blocks of >= SNIPPET_MIN_LINES lines
                                become snippet_01.<ext>, snippet_02.<ext>, ...
  generated_<name>              files Claude created in the sandbox
  raw_reply_<time>.txt          the full, unsplit reply (old v3.6 layout).
                                Kept automatically if the run failed / was
                                interrupted / was cut off; otherwise deleted
                                unless KEEP_RAW_REPLY = True or --keep-raw.

  Existing files are never overwritten: a timestamp is added to the name.


---------------------------------------------------------------------------
ID, RUN-TIME AND REFUSAL LINES
---------------------------------------------------------------------------
  * Message ID : printed to the console at the START of every pass, as soon
                 as the stream opens, and listed in the notes-file header
                 (one line per pass).
  * Run time   : the streaming call is timed.  The console prints
                 "Runtime: ..." and the notes-file header shows
                     Runtime    : 4m 12s
                 This is written even if the run fails or is interrupted.
                 (Uploads are not included in the timing.)
  * Refusal    : if the API stops a pass with stop_reason == "refusal" (the
                 safety system declined to answer), a boxed message with the
                 message ID is printed to the console, the header Status line
                 says REFUSED, and a "[REFUSED BY SAFETY SYSTEM ...]" line is
                 written in the notes.  The script then exits with code 3.

  NOTE for A_Template_ResumeQuery_anthropic_v1.1.py: resume from the
  raw_reply_<time>.txt file (kept automatically for incomplete runs), NOT
  from the notes file -- the notes file no longer contains the code.  The
  raw file has the same layout as the v3.6 output file.  Do not try to
  resume a run that was refused: there is nothing to continue.

-------
OJO !!!
---------
API ERROR: Error code: 400 - 
{'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'too many total text bytes: 58842253 > 
32000000'}, 'request_id': 'req_011ChkraUdG8p4wktCt677yr'}

That error means a single request is carrying about 58.8 MB of text, and the API caps the total at 32 MB. 
Even under the cap you'd hit a second wall: 32 MB of text is roughly 8 million tokens, far beyond any model's 
context window (hundreds of thousands to about a million tokens). So the fix is to stop sending everything in 
one request.

Also, 128000 is the maximum allowed number of output tokens for claude-opus-5-5

See
    A_tmplt_SLIM+SHRINK_csv-png-tif_API-prompt_v1.0.py
    
    


-----------
REVISIONS
-----------
Revised : v3.3 -- all permitted file types, per-type examples,
                  reorganized input area, continuation / pause_turn fixes
Revised : v3.5 -- message ID (msg_...) printed per pass and written to the
                  output file; elapsed run time printed and written to the
                  output file (also on failure / interrupt)
Revised : v3.6 -- stop_reason == "refusal" is detected and reported clearly
                  (console box + block in the output file, with the message
                  ID); run_query() now returns (file ids, final stop_reason);
                  exit code 3 on refusal
Revised : v4.0 -- all outputs in Desktop/Outputs_AnalysisQuery_anthropic;
                  scripts / documents in the reply saved as separate files
                  of the proper type; the .txt keeps notes only; runtime
                  (and message IDs, status, file list) moved to the header
                  of the .txt; raw reply kept for incomplete runs
"""

from __future__ import annotations

import argparse
import mimetypes
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

try:
    import anthropic
    from anthropic import Anthropic
except ImportError:
    sys.exit("The 'anthropic' package is not installed.  Run:  pip install --upgrade anthropic")


# =========================================================================
#  SECTION 1 -- CONFIGURATION / USER SETTINGS  (edit these)
# =========================================================================

# ---- Directory that holds the input files ---------------------------------
DOC_DIR = Path("/home/bruce-vdb/Desktop")

# ---- Input files (on Desktop) --------------------------------------------------------
#   * One entry per line; add, remove or comment out (#) lines freely.
#   * Names are relative to DOC_DIR, or give an absolute path.
#   * Entry formats:
#         "file.ext"                      -> route chosen from the extension
#         ("file.ext", "container")       -> force a route:
#                                            "document" | "image" | "container"
INPUT_FILES = [
    # ---- PDF documents ----------------------------------------------
 #    "Woods_Resilience.pdf",

    # ---- Plain text / source code -----------------------------------

"RL_WF02a_v3.3.py",
"RL_WF02a_v3.2_description.pdf",

#    "ScriptChangeSuggestions.tex",
#    "Concentric.png",

    # ---- Images -----------------------------------------------------
    # "Screenshot.png",

    # ---- Other files (opened with Python in the sandbox) -------------
    # "Sales_2025.xlsx",
]

# ---- EXAMPLES: one or more for every supported file type --------------
#   Copy any line into INPUT_FILES above (and change the name).
#
#   PDF  (route: document) ..............................................
#     "Annual_Report_2025.pdf",
#
#   PLAIN TEXT  (route: document; file must be UTF-8 text) ..............
#     "Notes.txt",              "README.md",            "Manual.rst",
#     "Data.csv",               "Data.tsv",             "Server.log",
#     "Config.json",            "Records.jsonl",        "Settings.yaml",
#     "Settings.yml",           "pyproject.toml",       "Setup.ini",
#     "Feed.xml",               "Page.html",            "Style.css",
#     "Paper.tex",              "Refs.bib",             "Subtitles.srt",
#     "Notebook.ipynb",         "Makefile",             "Dockerfile",
#
#   SOURCE CODE  (route: document) ......................................
#     "Script.py",   "App.js",   "App.ts",    "Main.java",  "Main.c",
#     "Main.cpp",    "Lib.h",    "Prog.cs",   "Main.go",    "Main.rs",
#     "Tool.rb",     "Index.php","Run.sh",    "Run.bat",    "Run.ps1",
#     "Query.sql",   "Model.R",  "Calc.m",    "App.swift",  "App.kt",
#
#   IMAGES  (route: image) ..............................................
#     "Photo.jpg",   "Photo.jpeg",   "Chart.png",   "Anim.gif",   "Pic.webp",
#
#   OTHER FILES  (route: container -- Claude uses Python to open them) ...
#     "Sales_2025.xlsx",        "Legacy.xls",           "Sheet.ods",
#     "Contract.docx",          "Letter.odt",           "Deck.pptx",
#     "Archive.zip",            "Backup.tar.gz",        "Table.parquet",
#     "Inventory.sqlite",       "Arrays.npy",           "Scan.tiff",
#     "Bitmap.bmp",             "Drawing.svg",          "Ebook.epub",
#
#   FORCING A ROUTE  (tuple form) .......................................
#     ("Big_Dataset.csv", "container"),  # analyze with code, not read as text
#     ("Vector.svg", "document"),        # read SVG markup as text
#     ("Photo.png", "container"),        # process the image with Python (PIL)


################
# PROMPT
#################
# ---- Use adjacent string literals = no stray spaces ----------

    # User-level message
usr_msg = (
    "Monitoring qualitative change in complex adaptive systems is a matter of finding appropriate "
    "scale-dependent metrics. For example, the general state of both humans and Planet Earth can be "
    "assessed by temperature above a baseline. Indigenous people worldwide have used high-level biotic "
    "and climatic cues to assess changes and make plans of action; one of the most famous being the "
    "Eastern U.S. indigenous agricultural tradition that tracks white oak leaves as an ecosystem cue for "
    "corn planting. Because monitoring agroecosytems at the landscape scale is fraught with "
    "casual-seeking detailed metrics and statistics, I have developed a simple metric, the VIBE Index or "
    "VIBEdex, to track the general, qualitative health of the landscape. The term <health> in this "
    "context refers to the qualitative capacity of the area to provide ecosystem services over time. The "
    "fundamental basis for VIBEdex is the classical energy of a simple harmonic oscillator; that is, "
    "seasonal cycles outside tropical latitudes undergo waves of net primary productivity which in turn, "
    "create ecosystems. Of course, ecosystem structure is a function of many core factors such as "
    "terrain, altitude, rainfall, soil type, etc. VIBEdex ignores these factors, or more factually, "
    "assumes their effects ultimately will bubble-up and will be registered as changes in ecosystem "
    "health. VIBEdex is a proxy for the total aggragate biological effects of the total life force in a "
    "region of interest for a defined area of the Earth's surface. VIBEdex should be able to evaluate "
    "the qualitative productivity, sustainability, resilience, and ecosystem service delivery of "
    "agroecosystem landscapes in much the same way as measuring human body temperature indicates "
    "relative levels of health or illness. VIBEdex tries to capture the total abiotic and biotic "
    "transformational effects generated by all of the interactions of all of the living organisms in the "
    "defined area. The total transformational effects are the net result of myriad interactions between "
    "living organisms (as complex adaptive systems) and their biotic and abiotic environments at "
    "different spatial and temporal scales. VIBEdex does not seek to define casuality, but only tries to "
    "capture qualitative changes in an ecosystem over time. VIBEdex assumes that Spectral Variability "
    "Hypothesis is valid and that fragmentaion (disturbance) patterns have a massive impact on ecosystem "
    "health. Please review the attached Python script and accompanying .pdf document and analyze, "
    "scrutinize, and critique the VIBE Index given its purpose and assumptions as stated above. Provide "
    "all of your comments and suggestions for improvement in a .tex file. Please note that the T_mesh "
    "threshold is now >= 0.45 and not 0.60. Thank you!"
)

    # System-level message, Optional (None = no system prompt)
sys_msg = "You are an expert i) in evaluating complex adaptive systems, ii) in geospatial analysis, iii) in Python, and iv) in writing .tex documents."

# ---- Output -------------------------------------------------------------
OUTPUT_DIR = DOC_DIR / "Outputs_AnalysisQuery_anthropic"  # created if missing
OUTPUT_FILE = "QueryResponse_Anthropic.txt"  # NOTES file (prose + run info only)
APPEND_MODE = True              # True = append each run; False = overwrite
SPLIT_CODE_INTO_FILES = True    # save scripts/documents in the reply as separate files
SNIPPET_MIN_LINES = 10          # untagged code blocks shorter than this stay in the notes
KEEP_RAW_REPLY = False          # True = always keep raw_reply_<time>.txt (it is kept
                                #        automatically when a run is incomplete/fails)
DOWNLOAD_GENERATED_FILES = True # save files Claude creates in the sandbox
GENERATED_PREFIX = "generated_" # prefix for those saved files

# ---- Unknown extensions -------------------------------------------------
#   "container" = send to the sandbox (any file type allowed)
#   "error"     = refuse unknown extensions
UNKNOWN_TYPE_POLICY = "container"

# ---- Model / output size -----------------------------------------------
MODEL = "claude-opus-5-6"   # or another current model id
#MODEL = "claude-fable-5-1" 
MAX_TOKENS = 128000          # lower this if the API rejects it for your model
MAX_CONTINUATIONS = 2       # extra passes if the reply is cut off / paused


# =========================================================================
#  SECTION 2 -- FIXED SETTINGS  (normally no need to edit)
# =========================================================================

FILES_API_BETA = "files-api-2025-04-14"
CODE_EXECUTION_BETA = "code-execution-2025-08-25"
CODE_EXECUTION_TOOL = {"type": "code_execution_20250825", "name": "code_execution"}

MAX_UPLOAD_BYTES = 500 * 1024 * 1024        # Files API per-file limit

ROUTES = ("document", "image", "container")

EXIT_REFUSED = 3                            # exit code when the API refuses

# Text-like files -> document block with MIME text/plain
TEXT_EXTENSIONS = {
    # prose / markup / data
    ".txt", ".text", ".md", ".markdown", ".rst", ".csv", ".tsv", ".log",
    ".json", ".jsonl", ".ndjson", ".xml", ".html", ".htm", ".css",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env", ".properties",
    ".tex", ".bib", ".srt", ".vtt", ".ipynb", ".svg",
    # source code
    ".py", ".pyw", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".java", ".c",
    ".h", ".cpp", ".cc", ".hpp", ".cs", ".go", ".rs", ".rb", ".php",
    ".pl", ".lua", ".sh", ".bash", ".zsh", ".bat", ".cmd", ".ps1", ".sql",
    ".r", ".m", ".swift", ".kt", ".scala", ".dart", ".vb", ".f90",
}
TEXT_FILENAMES = {"makefile", "dockerfile", "readme", "license", "changelog"}

# Images -> image block
IMAGE_TYPES = {
    ".jpg":  "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png":  "image/png",
    ".gif":  "image/gif",
    ".webp": "image/webp",
}

# Known binary formats -> container_upload (sandbox + code execution)
CONTAINER_TYPES = {
    ".xlsx":    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".xls":     "application/vnd.ms-excel",
    ".ods":     "application/vnd.oasis.opendocument.spreadsheet",
    ".docx":    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc":     "application/msword",
    ".odt":     "application/vnd.oasis.opendocument.text",
    ".rtf":     "application/rtf",
    ".pptx":    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".ppt":     "application/vnd.ms-powerpoint",
    ".odp":     "application/vnd.oasis.opendocument.presentation",
    ".epub":    "application/epub+zip",
    ".zip":     "application/zip",
    ".tar":     "application/x-tar",
    ".gz":      "application/gzip",
    ".7z":      "application/x-7z-compressed",
    ".parquet": "application/vnd.apache.parquet",
    ".feather": "application/octet-stream",
    ".npy":     "application/octet-stream",
    ".npz":     "application/octet-stream",
    ".pkl":     "application/octet-stream",
    ".h5":      "application/x-hdf5",
    ".sqlite":  "application/vnd.sqlite3",
    ".db":      "application/vnd.sqlite3",
    ".bmp":     "image/bmp",
    ".tif":     "image/tiff",
    ".tiff":    "image/tiff",
    ".heic":    "image/heic",
    ".ico":     "image/x-icon",
}

CONTINUE_PROMPT = (
    "Your previous reply was cut off by the output-token limit. "
    "Continue exactly where you stopped -- no preamble, no repeated text. "
    "If you stopped inside a code block, continue the code directly; "
    "do not open a new code block."
)

# Appended to the system prompt so complete files can be split out reliably
FILE_OUTPUT_INSTRUCTIONS = """\
OUTPUT FORMAT FOR FILES
Your reply is post-processed: each complete file you write is saved as a
separate file, and the remaining prose is saved as a plain-text notes file.
- When you provide a complete file (a script, LaTeX document, config file,
  data file, etc.), put it in ONE fenced code block whose opening line gives
  the language and a file name, for example:
      ```python file=fixed_script.py
      ```latex file=report.tex
      ```bash file=run_pipeline.sh
- Use a descriptive file name with the correct extension; every file name
  must be unique within your reply.
- Give the complete file contents. Do not split one file across several
  code blocks and do not use placeholders such as "... rest unchanged ...".
- If the file itself contains lines of three backticks, open and close its
  block with four backticks instead.
- Keep explanations, comments and notes outside the code blocks; the notes
  file is plain text, so keep formatting simple."""

# Code-block language tag -> file extension (for untagged snippets)
LANG_EXT = {
    "python": ".py", "py": ".py", "python3": ".py", "ipython": ".py",
    "latex": ".tex", "tex": ".tex", "bibtex": ".bib", "bib": ".bib",
    "bash": ".sh", "sh": ".sh", "shell": ".sh", "zsh": ".sh",
    "console": ".txt", "powershell": ".ps1", "ps1": ".ps1",
    "bat": ".bat", "batch": ".bat", "cmd": ".bat",
    "javascript": ".js", "js": ".js", "typescript": ".ts", "ts": ".ts",
    "tsx": ".tsx", "jsx": ".jsx",
    "json": ".json", "jsonl": ".jsonl", "yaml": ".yaml", "yml": ".yaml",
    "toml": ".toml", "ini": ".ini", "xml": ".xml", "html": ".html",
    "css": ".css", "svg": ".svg", "markdown": ".md", "md": ".md",
    "rst": ".rst", "csv": ".csv", "tsv": ".tsv", "sql": ".sql",
    "r": ".R", "matlab": ".m", "octave": ".m", "julia": ".jl",
    "c": ".c", "cpp": ".cpp", "c++": ".cpp", "h": ".h", "hpp": ".hpp",
    "csharp": ".cs", "cs": ".cs", "java": ".java", "kotlin": ".kt",
    "swift": ".swift", "go": ".go", "rust": ".rs", "rs": ".rs",
    "ruby": ".rb", "rb": ".rb", "php": ".php", "perl": ".pl", "lua": ".lua",
    "scala": ".scala", "dart": ".dart", "fortran": ".f90",
    "dockerfile": ".dockerfile", "makefile": ".mk",
    "diff": ".diff", "patch": ".patch",
    "text": ".txt", "txt": ".txt", "plaintext": ".txt",
}

# Opening fence: ``` or ~~~ (3+), optional info string ("python file=x.py")
FENCE_OPEN_RE = re.compile(r"^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})(?P<info>[^`]*)$")
FILE_NAME_RE = re.compile(
    r"""(?:^|\s)(?:file|filename|name|path)\s*[=:]\s*["']?(?P<name>[^\s"']+)""",
    re.IGNORECASE,
)


# =========================================================================
#  SECTION 3 -- HELPER FUNCTIONS
# =========================================================================

@dataclass
class InputFile:
    path: Path
    route: str          # "document" | "image" | "container"
    mime: str
    file_id: str = ""   # filled in after upload


@dataclass
class RunResult:
    """Filled in by run_query() as it goes, so partial results survive errors."""
    text_parts: list[str] = field(default_factory=list)
    msg_ids: list[str] = field(default_factory=list)
    generated: list[str] = field(default_factory=list)
    stop_reason: str | None = None
    error: str | None = None
    elapsed: float = 0.0

    @property
    def text(self) -> str:
        return "".join(self.text_parts)


@dataclass
class CodeBlock:
    lang: str
    name: str | None
    body: str
    raw: str            # original text incl. fences (used if left inline)
    closed: bool

    @property
    def n_lines(self) -> int:
        return len(self.body.splitlines())


@dataclass
class SavedFile:
    path: Path
    lines: int | None
    complete: bool
    source: str         # "reply" | "sandbox"


# ---- command line --------------------------------------------------------

def parse_args() -> argparse.Namespace:
    """Command-line options; every option defaults to the SECTION 1 value."""
    p = argparse.ArgumentParser(
        description="Send files of any permitted type + a prompt to Claude "
                    "and save the streamed reply.",
    )
    p.add_argument("files", nargs="*",
                   help="input files, route chosen by extension "
                        "(default: INPUT_FILES in the script)")
    p.add_argument("-c", "--container", nargs="+", default=[], metavar="FILE",
                   help="files to force into the code-execution sandbox")
    p.add_argument("-d", "--dir", type=Path, default=DOC_DIR,
                   help=f"folder for input files (default: {DOC_DIR})")
    p.add_argument("--out-dir", type=Path, default=OUTPUT_DIR,
                   help=f"folder for ALL outputs (default: {OUTPUT_DIR})")
    p.add_argument("-p", "--prompt", default=None,
                   help="prompt text (default: usr_msg in the script)")
    p.add_argument("--prompt-file", type=Path, default=None,
                   help="read the prompt from a text file")
    p.add_argument("-s", "--system", default=sys_msg,
                   help="optional system prompt")
    p.add_argument("-o", "--output", default=OUTPUT_FILE,
                   help=f"notes file name (default: {OUTPUT_FILE})")
    p.add_argument("--overwrite", action="store_true",
                   help="overwrite the notes file instead of appending")
    p.add_argument("--keep-raw", action="store_true",
                   help="always keep the unsplit reply (raw_reply_<time>.txt)")
    p.add_argument("-m", "--model", default=MODEL,
                   help=f"model id (default: {MODEL})")
    p.add_argument("--max-tokens", type=int, default=MAX_TOKENS,
                   help=f"max output tokens per pass (default: {MAX_TOKENS})")
    p.add_argument("--max-continuations", type=int, default=MAX_CONTINUATIONS,
                   help=f"extra passes if cut off/paused (default: {MAX_CONTINUATIONS})")
    p.add_argument("--dry-run", action="store_true",
                   help="show how each file would be sent, then exit (no upload)")
    p.add_argument("--list-types", action="store_true",
                   help="list supported file extensions, then exit")
    p.add_argument("--purge-all", action="store_true",
                   help="delete EVERY file in your Anthropic Files workspace, then exit")
    args = p.parse_args()
    args.dir = args.dir.expanduser()
    args.out_dir = args.out_dir.expanduser()
    return args


def list_types() -> None:
    """Print every supported extension grouped by route."""
    def show(title: str, exts) -> None:
        print(f"\n{title}")
        print("  " + "  ".join(sorted(exts)))
    show("document (PDF):", [".pdf"])
    show("document (plain text, must be UTF-8):", TEXT_EXTENSIONS)
    print("  also extension-less: " + ", ".join(sorted(TEXT_FILENAMES)))
    show("image:", IMAGE_TYPES)
    show("container (opened with Python in the sandbox):", CONTAINER_TYPES)
    if UNKNOWN_TYPE_POLICY == "container":
        print("\n  ...plus ANY other extension (UNKNOWN_TYPE_POLICY = 'container')")
    print()


# ---- client / prompt -----------------------------------------------------

def make_client() -> Anthropic:
    """Create the API client (key read from the ANTHROPIC_API_KEY env var)."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        sys.exit("ERROR: environment variable ANTHROPIC_API_KEY is not set.")
    return Anthropic(api_key=api_key)


def resolve_prompt(args: argparse.Namespace) -> str:
    """Prompt priority: --prompt-file, then --prompt, then usr_msg."""
    if args.prompt_file:
        path = args.prompt_file.expanduser()
        if not path.is_absolute():
            path = args.dir / path
        if not path.is_file():
            sys.exit(f"ERROR: prompt file not found: {path}")
        return path.read_text(encoding="utf-8").strip()
    return args.prompt if args.prompt else usr_msg


def build_system_prompt(base: str | None) -> str | None:
    """User system prompt + the file-output instructions (if splitting)."""
    if not SPLIT_CODE_INTO_FILES:
        return base
    return f"{base}\n\n{FILE_OUTPUT_INSTRUCTIONS}" if base else FILE_OUTPUT_INSTRUCTIONS


# ---- run time ------------------------------------------------------------

def fmt_elapsed(seconds: float) -> str:
    """Seconds -> 'Hh MMm SSs' (or 'Mm SSs' / 'Ss')."""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


# ---- input files ---------------------------------------------------------

def container_mime(path: Path) -> str:
    """MIME type for a sandbox upload (any type is allowed)."""
    ext = path.suffix.lower()
    if ext in CONTAINER_TYPES:
        return CONTAINER_TYPES[ext]
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def detect_route(path: Path) -> tuple[str | None, str | None]:
    """(route, mime) from the file extension; (None, None) if unknown."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return "document", "application/pdf"
    if ext in TEXT_EXTENSIONS or (not ext and path.name.lower() in TEXT_FILENAMES):
        return "document", "text/plain"
    if ext in IMAGE_TYPES:
        return "image", IMAGE_TYPES[ext]
    if ext in CONTAINER_TYPES:
        return "container", CONTAINER_TYPES[ext]
    return None, None


def check_text_file(path: Path) -> str | None:
    """Return a problem description if the file is not usable as text."""
    data = path.read_bytes()
    if not data.strip():
        return "file is empty"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return ("not UTF-8 text -- re-save it as UTF-8, or use "
                f'("{path.name}", "container")')
    return None


def normalize_entries(entries) -> list[tuple[str, str]]:
    """Accept "name" or ("name", "route") and return (name, route) pairs."""
    pairs = []
    for entry in entries:
        if isinstance(entry, (tuple, list)):
            if len(entry) != 2:
                sys.exit(f"ERROR: bad INPUT_FILES entry {entry!r}; "
                         'use "name" or ("name", "route")')
            pairs.append((str(entry[0]), str(entry[1]).strip().lower()))
        else:
            pairs.append((str(entry), "auto"))
    return pairs


def resolve_files(entries, doc_dir: Path) -> list[InputFile]:
    """Turn entries into InputFile objects; stop on any problem."""
    files, problems = [], []
    for name, route in normalize_entries(entries):
        path = Path(name).expanduser()
        if not path.is_absolute():
            path = doc_dir / path

        if not path.is_file():
            problems.append(f"  not found:            {path}")
            continue
        if path.stat().st_size > MAX_UPLOAD_BYTES:
            problems.append(f"  larger than 500 MB:   {path}")
            continue
        if route not in ("auto",) + ROUTES:
            problems.append(f"  unknown route '{route}' (use {', '.join(ROUTES)}): {path}")
            continue

        auto_route, auto_mime = detect_route(path)

        if route == "auto":
            if auto_route is None:
                if UNKNOWN_TYPE_POLICY == "container":
                    route, mime = "container", container_mime(path)
                else:
                    problems.append(f"  unsupported type:     {path}")
                    continue
            else:
                route, mime = auto_route, auto_mime
        elif route == "document":
            if auto_mime not in ("application/pdf", "text/plain"):
                problems.append(f"  not PDF/text, cannot be a document: {path}")
                continue
            mime = auto_mime
        elif route == "image":
            if auto_route != "image":
                problems.append(f"  not jpg/png/gif/webp, cannot be an image: {path}")
                continue
            mime = auto_mime
        else:  # container accepts anything
            mime = container_mime(path)

        if route == "document" and mime == "text/plain":
            issue = check_text_file(path)
            if issue:
                problems.append(f"  {issue}: {path}")
                continue

        files.append(InputFile(path, route, mime))

    if problems:
        sys.exit("ERROR: problem(s) with input files:\n" + "\n".join(problems))
    if not files:
        sys.exit("ERROR: no input files given.")
    return files


def show_routing(files: list[InputFile]) -> None:
    """Print a table of how each file will be sent."""
    print(f"\n{'file':40} {'route':10} mime")
    print(f"{'-' * 40} {'-' * 10} {'-' * 28}")
    for f in files:
        print(f"{f.path.name[:40]:40} {f.route:10} {f.mime}")
    if any(f.route == "container" for f in files):
        print("\n(container files enable the code-execution tool for this run)")
    print()


# ---- upload / request ----------------------------------------------------

def upload_files(client: Anthropic, files: list[InputFile],
                 uploaded: list[InputFile]) -> None:
    """Upload each file. Successes are appended to `uploaded` immediately,
    so the caller can clean up even if a later upload fails."""
    for item in files:
        with open(item.path, "rb") as fh:
            # httpx needs a str filename, not a Path -> use path.name
            result = client.beta.files.upload(file=(item.path.name, fh, item.mime))
        item.file_id = result.id
        uploaded.append(item)
        print(f"Uploaded {item.path.name} [{item.route}] -> {result.id}")


def build_content(uploaded: list[InputFile], prompt: str) -> list[dict]:
    """Documents, labeled images and container uploads first; prompt last."""
    blocks: list[dict] = []
    container_names = []
    for item in uploaded:
        if item.route == "document":
            blocks.append({
                "type": "document",
                "source": {"type": "file", "file_id": item.file_id},
                "title": item.path.name,             # must be a str
            })
        elif item.route == "image":
            blocks.append({"type": "text", "text": f"Image: {item.path.name}"})
            blocks.append({
                "type": "image",
                "source": {"type": "file", "file_id": item.file_id},
            })
        else:
            blocks.append({"type": "container_upload", "file_id": item.file_id})
            container_names.append(item.path.name)

    if container_names:
        blocks.append({
            "type": "text",
            "text": ("These files were uploaded to your code-execution "
                     "container; open them with Python as needed: "
                     + ", ".join(container_names)),
        })
    blocks.append({"type": "text", "text": prompt})
    return blocks


def assistant_blocks(message) -> list:
    """Assistant content to send back, minus empty text blocks (API rejects them)."""
    return [b for b in message.content
            if not (b.type == "text" and not b.text.strip())]


def find_generated_file_ids(message) -> list[str]:
    """File ids of files Claude created in the sandbox during this pass."""
    ids = []
    for block in message.content:
        if block.type in ("bash_code_execution_tool_result",
                          "code_execution_tool_result"):
            result = getattr(block, "content", None)
            for item in getattr(result, "content", None) or []:
                fid = getattr(item, "file_id", None)
                if fid:
                    ids.append(fid)
    return ids


# ---- refusal reporting ---------------------------------------------------

def report_refusal(message, msg_id: str, pass_no: int, model: str) -> str:
    """Print a boxed refusal notice (stop_reason == 'refusal') to the console
    and return the matching line for the output files."""
    bar = "=" * 70
    # Optional extra detail; printed only if the API supplies it.
    details = getattr(message, "stop_details", None)
    detail_line = f"Details      : {details}\n" if details else ""
    out_tokens = getattr(message.usage, "output_tokens", "?")

    print(
        f"\n{bar}\n"
        f" REFUSED BY SAFETY SYSTEM\n"
        f"{bar}\n"
        f" The API stopped this request (stop_reason = refusal).\n"
        f" This is NOT a crash or a connection problem.\n"
        f"\n"
        f" Message ID   : {msg_id}\n"
        f" Pass         : {pass_no}\n"
        f" Model        : {model}\n"
        f" Output tokens: {out_tokens}\n"
        f"{detail_line}"
        f"\n"
        f" What to try:\n"
        f"   1. Run with another model, e.g.  -m claude-opus-5-5\n"
        f"   2. Send the input files one at a time to find which one triggers it\n"
        f"   3. If you believe it is a false positive, quote the message ID to\n"
        f"      Anthropic support\n"
        f"{bar}\n"
    )
    return (f"\n\n[REFUSED BY SAFETY SYSTEM -- stop_reason = refusal | "
            f"pass {pass_no} | model {model} | message id: {msg_id}]\n")


def run_query(client: Anthropic, messages: list[dict], raw, result: RunResult,
              *, model: str, max_tokens: int, max_continuations: int,
              system: str | None, use_code_execution: bool) -> None:
    """Stream the reply into the raw file AND into `result` (so nothing is
    lost if the run dies). Continues automatically if the reply is cut off
    (max_tokens) or paused by a long tool run (pause_turn)."""
    betas = [FILES_API_BETA] + ([CODE_EXECUTION_BETA] if use_code_execution else [])
    container_id = None

    def emit(text: str) -> None:
        raw.write(text)
        raw.flush()
        result.text_parts.append(text)

    for attempt in range(max_continuations + 1):
        request = dict(model=model, max_tokens=max_tokens,
                       messages=messages, betas=betas)
        if system:
            request["system"] = system
        if use_code_execution:
            request["tools"] = [CODE_EXECUTION_TOOL]
        if container_id:
            request["container"] = container_id       # reuse the same sandbox

        msg_id = None
        with client.beta.messages.stream(**request) as stream:
            for event in stream:
                if event.type == "message_start":
                    # msg_... id, available as soon as the stream opens
                    msg_id = event.message.id
                    result.msg_ids.append(msg_id)
                    print(f"Pass {attempt + 1}: message id = {msg_id}")
                    if attempt == 0:
                        # raw file keeps the v3.6 layout (for ResumeQuery v1.1)
                        raw.write(f"[message id: {msg_id}]\n")
                        raw.flush()
                elif event.type == "content_block_start" and \
                        event.content_block.type == "server_tool_use":
                    emit("\n[... Claude is running code in the sandbox ...]\n")
                elif event.type == "content_block_delta" and \
                        event.delta.type == "text_delta":
                    emit(event.delta.text)
            final = stream.get_final_message()

        if msg_id is None:
            msg_id = final.id
            result.msg_ids.append(msg_id)

        result.stop_reason = final.stop_reason
        print(f"Pass {attempt + 1}: stop_reason = {final.stop_reason}, "
              f"input tokens = {final.usage.input_tokens}, "
              f"output tokens = {final.usage.output_tokens}")

        container = getattr(final, "container", None)
        if container is not None:
            container_id = container.id
        result.generated.extend(find_generated_file_ids(final))

        if final.stop_reason == "refusal":            # safety system said no
            emit(report_refusal(final, msg_id, attempt + 1, model))
            return

        if final.stop_reason not in ("max_tokens", "pause_turn"):
            return                                    # finished normally

        if attempt == max_continuations:              # out of retries
            warning = ("\n\n[WARNING: reply still incomplete "
                       f"(stop_reason = {final.stop_reason}) after all "
                       "continuation passes. Raise MAX_TOKENS or "
                       "MAX_CONTINUATIONS.]\n")
            emit(warning)
            print(warning)
            return

        blocks = assistant_blocks(final)
        if not blocks:
            print("Reply was empty -- cannot continue.")
            return
        messages.append({"role": "assistant", "content": blocks})

        if final.stop_reason == "max_tokens":
            messages.append({"role": "user", "content": CONTINUE_PROMPT})
            print("Reply hit max_tokens -- requesting continuation...")
        else:  # pause_turn: resend as-is so Claude resumes its own turn
            print("Long tool run paused -- resuming...")


# ---- splitting the reply into notes + files -----------------------------

def safe_name(name: str | None) -> str | None:
    """Reduce a model-supplied file name to a safe bare file name."""
    if not name:
        return None
    name = name.strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    name = re.sub(r"[^\w.+\-]", "_", name)
    if not name or set(name) <= {"."}:
        return None
    return name


def unique_path(out_dir: Path, name: str, taken: set[str]) -> Path:
    """out_dir/name, or a timestamped variant if that name is already used."""
    dest = out_dir / name
    if dest.exists() or dest.name in taken:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = dest.with_name(f"{dest.stem}_{stamp}{dest.suffix}")
        dest, n = base, 2
        while dest.exists() or dest.name in taken:
            dest = base.with_name(f"{base.stem}_{n}{base.suffix}")
            n += 1
    taken.add(dest.name)
    return dest


def parse_info(info: str) -> tuple[str, str | None]:
    """Fence info string -> (language, file name or None)."""
    info = info.strip()
    tokens = info.split()
    first = tokens[0] if tokens else ""
    m = FILE_NAME_RE.search(info)
    name = m.group("name") if m else None
    lang = ""
    if first and "=" not in first and not FILE_NAME_RE.match(first):
        if name is None and "." in first.strip(".") and first.lower() not in LANG_EXT:
            name = first                              # e.g. ```fixed_script.py
        else:
            lang = first.lower().strip("{}.")
    return lang, name


def split_reply(text: str) -> list[str | CodeBlock]:
    """Split the reply into prose strings and CodeBlock objects."""
    parts: list[str | CodeBlock] = []
    prose: list[str] = []
    cur = None                                        # open block state

    def close(closed: bool) -> None:
        lang, name = parse_info(cur["info"])
        parts.append(CodeBlock(lang, name, "".join(cur["body"]),
                               "".join(cur["raw"]), closed))

    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        if cur is None:
            m = FENCE_OPEN_RE.match(bare)
            if m:
                parts.append("".join(prose))
                prose = []
                cur = {"indent": m.group("indent"), "fence": m.group("fence"),
                       "info": m.group("info"), "body": [], "raw": [line]}
            else:
                prose.append(line)
            continue

        cur["raw"].append(line)
        s, fence = bare.strip(), cur["fence"]
        if s and set(s) == {fence[0]} and len(s) >= len(fence):
            close(True)
            cur = None
        else:
            ind = cur["indent"]
            cur["body"].append(line[len(ind):] if ind and line.startswith(ind) else line)

    if cur is not None:                               # reply ended inside a block
        close(False)
    parts.append("".join(prose))
    return parts


def extract_code_files(text: str, out_dir: Path,
                       taken: set[str]) -> tuple[str, list[SavedFile]]:
    """Save code blocks as files; return (notes text, saved files)."""
    notes: list[str] = []
    saved: list[SavedFile] = []
    snippet_no = 0
    for part in split_reply(text):
        if isinstance(part, str):
            notes.append(part)
            continue
        fname = safe_name(part.name)
        if fname is None and part.n_lines < SNIPPET_MIN_LINES:
            notes.append(part.raw)                    # short example: keep inline
            continue
        if fname is None:
            snippet_no += 1
            fname = f"snippet_{snippet_no:02d}{LANG_EXT.get(part.lang, '.txt')}"

        dest = unique_path(out_dir, fname, taken)
        body = part.body if part.body.endswith("\n") else part.body + "\n"
        dest.write_text(body, encoding="utf-8")
        if body.startswith("#!"):
            dest.chmod(0o755)                         # runnable script
        saved.append(SavedFile(dest, part.n_lines, part.closed, "reply"))
        flag = "" if part.closed else \
            " -- INCOMPLETE: the reply ended inside this block"
        notes.append(f"[File saved: {dest.name} ({part.n_lines} lines){flag}]\n")
        print(f"Saved file from reply -> {dest}")

    body = re.sub(r"\n{4,}", "\n\n\n", "".join(notes))
    return body, saved


# ---- notes file ----------------------------------------------------------

def describe_status(result: RunResult) -> str:
    if result.error:
        return f"FAILED -- {result.error} (partial reply below)"
    sr = result.stop_reason
    if sr == "refusal":
        return "REFUSED BY SAFETY SYSTEM (stop_reason = refusal)"
    if sr in ("max_tokens", "pause_turn"):
        return (f"INCOMPLETE (stop_reason = {sr}) -- raise MAX_TOKENS "
                "or MAX_CONTINUATIONS")
    if sr is None:
        return "unknown (no reply received)"
    return f"complete (stop_reason = {sr})"


def build_header(*, started: datetime, elapsed: float, model: str,
                 files: list[InputFile], result: RunResult,
                 saved: list[SavedFile], out_dir: Path,
                 raw_note: str | None) -> str:
    """Per-run header for the notes file (runtime near the top)."""
    bar = "=" * 70

    def block(label: str, items: list[str]) -> list[str]:
        items = items or ["(none)"]
        return ([f" {label:<11}: {items[0]}"] +
                [f" {'':<11}  {it}" for it in items[1:]])

    ids = [f"{mid}  (pass {i})" for i, mid in enumerate(result.msg_ids, 1)]
    outs = []
    for s in saved:
        if s.source == "sandbox":
            outs.append(f"{s.path.name}  (created in sandbox)")
        else:
            inc = "" if s.complete else ", INCOMPLETE"
            outs.append(f"{s.path.name}  ({s.lines} lines{inc})")

    lines = [
        bar,
        f" {'Run':<11}: {started:%Y-%m-%d %H:%M:%S}",
        f" {'Runtime':<11}: {fmt_elapsed(elapsed)}  (streaming only; uploads not included)",
        f" {'Model':<11}: {model}",
        f" {'Status':<11}: {describe_status(result)}",
        *block("Message ID", ids),
        *block("Input", [f"{f.path.name} [{f.route}]" for f in files]),
        *block("Output", outs),
        f" {'Folder':<11}: {out_dir}",
    ]
    if raw_note:
        lines.append(f" {'Raw reply':<11}: {raw_note}")
    lines.append(bar)
    return "\n".join(lines)


def finalize_outputs(client: Anthropic, *, result: RunResult, started: datetime,
                     model: str, files: list[InputFile], out_dir: Path,
                     notes_path: Path, mode: str, raw_path: Path,
                     keep_raw: bool) -> None:
    """Split the reply into files, save sandbox files, write the notes file."""
    taken = {notes_path.name, raw_path.name}

    if SPLIT_CODE_INTO_FILES:
        notes_body, saved = extract_code_files(result.text, out_dir, taken)
    else:
        notes_body, saved = result.text, []

    if result.generated and DOWNLOAD_GENERATED_FILES:
        saved += save_generated_files(client, result.generated, out_dir, taken)

    incomplete = (result.error is not None or
                  result.stop_reason in ("max_tokens", "pause_turn", None))
    if incomplete:
        raw_note = f"{raw_path.name}  (kept: run incomplete -- resume from this file)"
    elif keep_raw:
        raw_note = f"{raw_path.name}  (kept: KEEP_RAW_REPLY / --keep-raw)"
    else:
        raw_note = None

    header = build_header(started=started, elapsed=result.elapsed, model=model,
                          files=files, result=result, saved=saved,
                          out_dir=out_dir, raw_note=raw_note)
    lead = ("\n\n" if mode == "a" and notes_path.exists()
            and notes_path.stat().st_size else "")
    body = notes_body.strip("\n") or "(the reply contained no prose)"
    with open(notes_path, mode, encoding="utf-8") as out:
        out.write(f"{lead}{header}\n\n{body}\n")

    if raw_note is None:
        raw_path.unlink(missing_ok=True)

    print(f"\nOutputs in {out_dir}")
    print(f"  notes -> {notes_path.name}")
    for s in saved:
        print(f"  file  -> {s.path.name}")
    if raw_note:
        print(f"  raw   -> {raw_path.name}")


# ---- generated files / cleanup ------------------------------------------

def save_generated_files(client: Anthropic, file_ids: list[str],
                         out_dir: Path, taken: set[str]) -> list[SavedFile]:
    """Download files Claude created, then delete them from the workspace."""
    saved = []
    for fid in dict.fromkeys(file_ids):               # de-duplicate, keep order
        try:
            meta = client.beta.files.retrieve_metadata(fid)
            name = safe_name(meta.filename) or fid
            dest = unique_path(out_dir, f"{GENERATED_PREFIX}{name}", taken)
            client.beta.files.download(fid).write_to_file(dest)
            print(f"Saved generated file -> {dest}")
            saved.append(SavedFile(dest, None, True, "sandbox"))
            client.beta.files.delete(fid)
        except Exception as e:
            print(f"Could not save generated file {fid}: {e}")
    return saved


def delete_uploads(client: Anthropic, uploaded: list[InputFile]) -> None:
    """Delete just the files uploaded during this run."""
    for item in uploaded:
        try:
            client.beta.files.delete(item.file_id)
            print(f"Deleted {item.path.name} ({item.file_id})")
        except Exception as e:
            print(f"Could not delete {item.path.name} ({item.file_id}): {e}")


def purge_workspace(client: Anthropic) -> None:
    """Delete EVERY file in the Files workspace (asks for confirmation)."""
    files = list(client.beta.files.list())
    if not files:
        print("Workspace is already empty.")
        return
    answer = input(f"Delete ALL {len(files)} file(s) in the workspace? [y/N] ")
    if answer.strip().lower() != "y":
        print("Cancelled.")
        return
    for f in files:
        try:
            client.beta.files.delete(f.id)
            print(f"Deleted {f.filename} ({f.id})")
        except Exception as e:
            print(f"Could not delete {f.filename} ({f.id}): {e}")


# =========================================================================
#  SECTION 4 -- MAIN
# =========================================================================

def main() -> int:
    args = parse_args()

    if args.list_types:
        list_types()
        return 0

    if args.purge_all:
        purge_workspace(make_client())
        return 0

    # CLI files (if any) replace INPUT_FILES for this run
    cli_entries = list(args.files) + [(name, "container") for name in args.container]
    files = resolve_files(cli_entries or INPUT_FILES, args.dir)
    show_routing(files)

    if args.dry_run:
        print(f"Outputs would go to: {args.out_dir}")
        print("Dry run -- nothing uploaded.")
        return 0

    prompt = resolve_prompt(args)
    system = build_system_prompt(args.system)
    client = make_client()

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    notes_path = out_dir / args.output
    mode = "w" if (args.overwrite or not APPEND_MODE) else "a"
    use_code_execution = any(f.route == "container" for f in files)

    started = datetime.now()
    raw_path = out_dir / f"raw_reply_{started:%Y%m%d_%H%M%S}.txt"

    uploaded: list[InputFile] = []
    result = RunResult()
    streaming_started = False
    exit_code = 0
    try:
        upload_files(client, files, uploaded)
        messages = [{"role": "user", "content": build_content(uploaded, prompt)}]

        with open(raw_path, "w", encoding="utf-8") as raw:
            # same layout as the v3.6 output file (ResumeQuery v1.1 compatible)
            raw.write(
                f"\n\n{'=' * 70}\n"
                f" Run: {started:%Y-%m-%d %H:%M:%S}  |  Model: {args.model}\n"
                f" Files: {', '.join(f'{f.path.name} [{f.route}]' for f in files)}\n"
                f"{'=' * 70}\n\n"
            )
            streaming_started = True
            t0 = time.perf_counter()                  # times the streaming call only
            try:
                run_query(
                    client, messages, raw, result,
                    model=args.model,
                    max_tokens=args.max_tokens,
                    max_continuations=args.max_continuations,
                    system=system,
                    use_code_execution=use_code_execution,
                )
            finally:
                # runs on success, API error, dropped connection and Ctrl+C
                result.elapsed = time.perf_counter() - t0
                raw.write(f"\n\n[Runtime: {fmt_elapsed(result.elapsed)}]\n")
                raw.flush()
                print(f"Runtime: {fmt_elapsed(result.elapsed)}")

        if result.stop_reason == "refusal":
            exit_code = EXIT_REFUSED

    except anthropic.APIError as e:
        result.error = f"API error: {e}"
        print(f"API ERROR: {e}", file=sys.stderr)
        exit_code = 1
    except KeyboardInterrupt:
        result.error = "interrupted by user (Ctrl+C)"
        print("\nInterrupted -- partial output (if any) will be saved.", file=sys.stderr)
        exit_code = 130
    finally:
        if streaming_started:
            try:
                finalize_outputs(
                    client, result=result, started=started, model=args.model,
                    files=files, out_dir=out_dir, notes_path=notes_path,
                    mode=mode, raw_path=raw_path,
                    keep_raw=KEEP_RAW_REPLY or args.keep_raw,
                )
            except Exception as e:
                print(f"Could not write the outputs ({e}). The full reply is "
                      f"in {raw_path}", file=sys.stderr)
        delete_uploads(client, uploaded)              # always clean up

    return exit_code


if __name__ == "__main__":
    sys.exit(main())

