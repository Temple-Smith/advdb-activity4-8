"""build_report.py — builds report/advdb-activity4-8_report.pdf from the repo's own outputs.

It pulls in docs/schema_diagram.png, docs/screenshots/*.png, docs/transformation_log.md and docs/team.csv,
so after editing the team table or re-running the ETL/dashboards you only need:   python report/build_report.py
"""
import csv
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "advdb-activity4-8_report.pdf"

REPO_URL = "https://github.com/YOUR-ACCOUNT/advdb-activity4-8"   # <-- put your real repository link here
COURSE = "DBAD 4000 Advanced Databases · Week 12 · Activity 4 (GL4)"
GROUP = "Group 8"
DATE = "December 2026"

BLUE = colors.HexColor("#257de0")
INK = colors.HexColor("#191919")
MUTED = colors.HexColor("#666666")
RULE = colors.HexColor("#d9d9d9")
HEAD_BG = colors.HexColor("#eef4fc")

ss = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=ss["Normal"], fontName="Helvetica", fontSize=11, leading=15, textColor=INK,
                      spaceAfter=6, alignment=TA_LEFT)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=9, leading=11.5, spaceAfter=0)
SMALL_B = ParagraphStyle("smallb", parent=SMALL, fontName="Helvetica-Bold")
CAP = ParagraphStyle("cap", parent=BODY, fontSize=9, leading=12, textColor=MUTED, spaceBefore=2, spaceAfter=10)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=INK,
                    spaceBefore=14, spaceAfter=8)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=BLUE,
                    spaceBefore=10, spaceAfter=4)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=24, leading=29, spaceAfter=4)
SUB = ParagraphStyle("sub", parent=BODY, fontSize=12, leading=16, textColor=MUTED)

CONTENT_W = letter[0] - 2 * 0.9 * inch


def p(text, style=BODY):
	return Paragraph(text, style)


def bullets(items):
	return ListFlowable([ListItem(p(t), leftIndent=12, value="•") for t in items],
	                    bulletType="bullet", start="•", leftIndent=14, bulletFontSize=9, spaceAfter=6)


def img(path, width=CONTENT_W):
	im = Image(str(path))
	im.drawHeight = im.imageHeight * width / im.imageWidth
	im.drawWidth = width
	return im


def table(rows, widths, header=True):
	data = [[p(str(c), SMALL_B if (header and i == 0) else SMALL) for c in r] for i, r in enumerate(rows)]
	t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
	style = [("VALIGN", (0, 0), (-1, -1), "TOP"),
	         ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
	         ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
	         ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
	if header:
		style += [("BACKGROUND", (0, 0), (-1, 0), HEAD_BG), ("LINEBELOW", (0, 0), (-1, 0), 1, BLUE)]
	t.setStyle(TableStyle(style))
	return t


def transformation_rows():
	lines = (ROOT / "docs" / "transformation_log.md").read_text(encoding="utf-8").splitlines()
	rows = [l.strip("|").split("|") for l in lines if l.startswith("|") and not l.startswith("|---")]
	return [[c.strip().replace("<", "&lt;") for c in r] for r in rows]


def team_rows():
	with open(ROOT / "docs" / "team.csv", newline="", encoding="utf-8") as f:
		r = list(csv.reader(f))
	return [["Team member", "Role", "Specific tasks"]] + r[1:]


def footer(canvas, doc):
	canvas.saveState()
	canvas.setFont("Helvetica", 8.5)
	canvas.setFillColor(MUTED)
	canvas.drawString(0.9 * inch, 0.55 * inch, f"advdb-activity4-8 · {GROUP} · Prairie Pantry Grocers data warehouse")
	canvas.drawRightString(letter[0] - 0.9 * inch, 0.55 * inch, f"Page {doc.page}")
	canvas.restoreState()


def build():
	s = []
	# ---------------------------------------------------------------- title
	s += [p("Retail Data Warehouse &amp; Analytics", TITLE),
	      p(f"Prairie Pantry Grocers · {GROUP} · {COURSE}", SUB),
	      p(f"{DATE} · Repository: <link href='{REPO_URL}' color='#257de0'>{REPO_URL}</link>", SUB),
	      Spacer(1, 10)]

	s += [p("1. Summary", H1),
	      p("We built a PostgreSQL data warehouse for Prairie Pantry Grocers, a simulated four-store grocery chain in the "
	        "Calgary area. The warehouse combines three operational sources (point-of-sale <b>sales</b>, weekly "
	        "<b>inventory</b> snapshots and the <b>customer</b>/loyalty file) in a star schema. A Python ETL cleans the "
	        "deliberately messy extracts and logs every fix. Three Plotly dashboards answer questions about sales trends, "
	        "inventory turnover and restocking, and customer segmentation and retention."),
	      p("<b>Data:</b> simulated with the course starter script <font face='Courier'>wk12_gl4_make_retail_data.py</font> "
	        "with <font face='Courier'>TEAM_NUMBER = 8</font> and all other settings at their defaults: 4 stores, "
	        "20 products in 5 categories, 300 customers, 12 weeks (Jan 5 to Mar 29, 2026), 2,186 raw sales lines and "
	        "960 inventory snapshots."),
	      p("<b>Tools:</b> PostgreSQL 18 · Python (pandas, psycopg2) · Plotly + Kaleido · Graphviz · GitHub.")]

	# ---------------------------------------------------------------- schema
	s += [PageBreak(), p("2. Warehouse schema", H1),
	      img(ROOT / "docs" / "schema_diagram.png"),
	      p("Figure 1. Star schema in the <font face='Courier'>dw</font> schema (full DDL in "
	        "<font face='Courier'>sql/01_schema.sql</font>). Orange tables are facts and blue tables are dimensions; "
	        "grey columns are derived during ETL.", CAP),
	      p("Design decisions", H2),
	      bullets([
	          "<b>Two fact tables share the dimensions</b> (a small fact constellation). <b>fact_sales</b> has one row per "
	          "receipt line (PK <i>sale_line_id</i>). <b>fact_inventory_snapshot</b> is a periodic snapshot with one row per "
	          "product per store per Monday (composite PK <i>date_key, store_key, product_key</i>).",
	          "<b>Primary and foreign keys:</b> every dimension has a surrogate key (SERIAL, or YYYYMMDD for dates) and keeps "
	          "the source's natural key as UNIQUE. Every key in a fact table is a FOREIGN KEY to its dimension, so "
	          "PostgreSQL rejects orphan rows.",
	          "<b>Conformed dimensions</b> (date, store, product) let sales and inventory be compared directly, which "
	          "is how inventory turnover is calculated.",
	          "<b>Star rather than snowflake:</b> category and supplier stay in dim_product. With 20 products, separate "
	          "tables would add joins without saving meaningful space.",
	          "A <b>staging</b> schema keeps the raw CSV text unchanged, so every clean-up can be traced back to the source."])]

	# ---------------------------------------------------------------- ETL
	s += [PageBreak(), p("3. ETL and transformations", H1),
	      p("<font face='Courier'>etl/etl.py</font> runs in four steps. (1) <b>Extract</b> the five CSVs as text and "
	        "bulk-load them unchanged into <i>staging</i> with COPY. (2) <b>Transform</b> them in pandas. (3) <b>Load</b> "
	        "the dimensions first, look up their surrogate keys, then load the facts, all in one transaction so a failed "
	        "run leaves nothing half-loaded. (4) <b>Log</b> each fix and how many rows it touched to "
	        "<font face='Courier'>docs/transformation_log.md</font>. The table below is that log."),
	      table(transformation_rows(), [0.3 * inch, 0.8 * inch, 1.85 * inch, 2.55 * inch, 0.8 * inch]),
	      Spacer(1, 8),
	      p("Reconciliation checks", H2),
	      bullets(["2,144 distinct sale lines in staging = 2,144 rows in fact_sales (2,186 raw - 42 duplicates).",
	               "Net sales of $49,292.78 match between staging (after de-duplication) and the warehouse.",
	               "0 orphan foreign keys; customer cities reduced from 15 spellings to the 5 real cities.",
	               "Returns are kept as negative lines, so every sales figure in this report is <b>net</b> of returns."])]

	# ---------------------------------------------------------------- dashboards
	shots = ROOT / "docs" / "screenshots"
	s += [PageBreak(), p("4. Analytical dashboards", H1),
	      p("Each dashboard is generated by <font face='Courier'>dashboards/build_dashboards.py</font> from the named "
	        "queries in <font face='Courier'>sql/02_analysis_queries.sql</font>. The interactive HTML versions (hover "
	        "tooltips, zoom, legend toggles) are in <font face='Courier'>dashboards/</font>."),
	      p("Dashboard 1: Sales performance by region, category and product", H2),
	      img(shots / "01_sales_dashboard.png"),
	      p("Figure 2. Sales dashboard. Net sales are after returns.", CAP),
	      bullets(["Net sales of <b>$49,293</b> over 12 weeks at a <b>35.3%</b> gross margin, from 867 receipts "
	               "(average basket $56.85). Returns are 3.0% of lines.",
	               "<b>Downtown (Central)</b> leads with $13,755. <b>Northgate (North)</b> is last at $11,199, about 19% lower. "
	               "Weekly regional sales swing widely (about $530 to $1,600), so a single week says little about a region.",
	               "<b>Produce</b> is the largest category ($13,058, 26% of sales) and <b>Carrots 2 lb</b> is the top product "
	               "($5,487). Dairy is the smallest category ($6,814)."])]

	s += [PageBreak(),
	      p("Dashboard 2: Inventory turnover and restocking frequency", H2),
	      img(shots / "02_inventory_dashboard.png"),
	      p("Figure 3. Inventory dashboard. Turnover = units sold over 12 weeks ÷ average total units on hand.", CAP),
	      bullets(["<b>Produce turns over fastest</b> (1.53×) and Household slowest (1.18×). Produce is also below its "
	               "reorder point most often (28.8% of snapshots), so the fastest-selling category is the one most at "
	               "risk of running short.",
	               "Products were below their reorder point in <b>231</b> weekly snapshots, and in <b>139 of them (60%)</b> "
	               "nothing was restocked that week. There were 14 stock-outs. This points to a replenishment process "
	               "that doesn't react to the reorder point.",
	               "<b>Downtown</b> restocked least often (15 events) and spends the least time below reorder (19.2%). "
	               "<b>Westhills</b> and <b>Riverside</b> restocked most (27 each) yet are still often below reorder, and "
	               "Westhills has the most stock-outs (5)."])]

	s += [PageBreak(),
	      p("Dashboard 3: Customer segmentation and retention", H2),
	      img(shots / "03_customer_dashboard.png"),
	      p("Figure 4. Customer dashboard. Retention = share of customers who bought in weeks 1 to 6 and bought again in weeks 7 to 12; "
	        "n = number of customers in weeks 1 to 6.", CAP),
	      bullets(["284 of 300 customers bought something. <b>Bronze customers spend as much per head as Gold</b> "
	               "($185 vs $172), so the tiers don't currently separate high-value shoppers. The tier rules may "
	               "need to be redesigned around actual spend.",
	               "<b>Gold has the best retention</b> (80.2%, n = 81) and Bronze the lowest (69.0%). The Unknown "
	               "group's 90% comes from only 10 customers, so it isn't a meaningful result.",
	               "<b>52 customers (18%) visited only once</b> in 12 weeks, which makes them an obvious win-back group. "
	               "Sales are spread evenly across the five cities ($8.7k to $10.6k)."])]

	s += [p("5. Summary of insights and recommendations", H1),
	      bullets(["<b>Fix replenishment first.</b> 60% of below-reorder situations went unrestocked. An automatic reorder "
	               "triggered by <i>below_reorder</i>, starting with Produce, should cut stock-outs.",
	               "<b>Use Downtown as the model</b> for the other stores. It has the highest sales and the fewest "
	               "below-reorder weeks with the fewest restocks.",
	               "<b>Redesign the loyalty tiers</b> around spend, and target the 18% of one-visit customers with a win-back offer.",
	               "<b>Fill the data gaps.</b> 19 customers have no loyalty tier, and the source systems should enforce "
	               "product-code format so the ETL doesn't have to fix it."]),
	      p("<i>Caveat: the data is simulated with random values, so these patterns show what the warehouse can answer "
	        "rather than real business behaviour.</i>", BODY)]

	# ---------------------------------------------------------------- cloud
	s += [p("6. Deploying the warehouse in the cloud", H1),
	      p("The same scripts would run unchanged against a managed PostgreSQL service such as <b>Neon</b>, "
	        "<b>Amazon RDS for PostgreSQL</b> or <b>Azure Database for PostgreSQL</b>, because they only read the standard "
	        "PG* connection variables. A practical setup:"),
	      bullets(["<b>Database:</b> a managed PostgreSQL instance in a Canadian region (e.g., AWS ca-central-1) to keep "
	               "customer data in Canada. The provider handles patching, high availability and storage scaling.",
	               "<b>Ingestion:</b> each store's nightly CSV extract lands in object storage (S3 or Azure Blob).",
	               "<b>ETL:</b> <font face='Courier'>etl.py</font> runs on a schedule as a serverless job (AWS Lambda / ECS "
	               "task, Azure Function, or a scheduled GitHub Actions workflow). Credentials come from the platform's "
	               "secrets store.",
	               "<b>Reporting:</b> the dashboards, or Power BI/Tableau, connect with the read-only "
	               "<i>analyst_reader</i> role. The heavy queries could later move to a read replica.",
	               "<b>Scaling path:</b> if data grows to many millions of rows, partition fact_sales by month or move "
	               "the dw schema to a columnar warehouse (Redshift, BigQuery, Snowflake). The star schema carries over as is."])]

	# ---------------------------------------------------------------- security
	s += [p("7. Security measures", H1),
	      table([["Area", "Measure"],
	             ["User access control",
	              "Least privilege, implemented in <font face='Courier'>sql/03_security.sql</font>: <b>etl_loader</b> writes "
	              "staging and dw; <b>analyst_reader</b> can only SELECT from dw, gets no access to raw staging, and sees "
	              "customers through <i>v_customer_analytics</i>, a view without names. Tested: the reader is refused "
	              "on dim_customer and staging. PUBLIC privileges are revoked."],
	             ["Encryption in transit",
	              "All connections require TLS (<font face='Courier'>sslmode=require</font>); managed services enforce this by default."],
	             ["Encryption at rest",
	              "Provider-managed AES-256 storage encryption, with keys in AWS KMS or Azure Key Vault. Backups and replicas are "
	              "encrypted too."],
	             ["Secrets",
	              "No passwords in code or Git. Scripts read PG* environment variables, .env is in .gitignore, and "
	              "production credentials live in a secrets manager and are rotated."],
	             ["Backups and recovery",
	              "Automated daily snapshots kept for 7 to 35 days with point-in-time recovery, plus a weekly "
	              "<font face='Courier'>pg_dump</font> copied to separate storage. A restore is tested each term. The warehouse "
	              "can also be fully rebuilt from the raw CSVs by re-running the ETL."],
	             ["Network and monitoring",
	              "Database reachable only from the ETL job and BI tool (private network / IP allow-list), with connection "
	              "and query logging turned on to audit who accessed customer data."],
	             ], [1.45 * inch, CONTENT_W - 1.45 * inch])]

	# ---------------------------------------------------------------- team
	s += [KeepTogether([p("8. Team contribution", H1),
	                    table(team_rows(), [1.6 * inch, 1.5 * inch, CONTENT_W - 3.1 * inch])])]

	doc = SimpleDocTemplate(str(OUT), pagesize=letter, leftMargin=0.9 * inch, rightMargin=0.9 * inch,
	                        topMargin=0.8 * inch, bottomMargin=0.85 * inch,
	                        title="advdb-activity4-8 report", author=GROUP)
	doc.build(s, onFirstPage=footer, onLaterPages=footer)
	print(f"Wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
	build()
