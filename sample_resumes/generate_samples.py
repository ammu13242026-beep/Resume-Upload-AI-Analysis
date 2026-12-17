"""Generate realistic sample resumes (PDF, DOCX, TXT, and scanned-PDF stub) for testing."""

from pathlib import Path
from docx import Document
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

OUT_DIR = Path(__file__).resolve().parent


SAMPLE_1_TEXT = """Maya Lin
maya.lin@example.dev | +1 (415) 555-0192 | San Francisco, CA

PROFESSIONAL SUMMARY
Senior Full-Stack & Cloud Software Engineer with 6+ years of experience building scalable event-driven web applications and machine learning data pipelines.

TECHNICAL SKILLS
Programming Languages: Python, JavaScript, SQL, HTML, CSS
Frameworks: Flask, Django, React, Node.js
Databases: PostgreSQL, MySQL, MongoDB
Cloud & DevOps: AWS, Docker, Kubernetes, Git
Specialties: Machine Learning

EXPERIENCE
Senior Software Engineer | Nimbus Data Systems (2022 - Present)
- Architected an event-driven Python and Flask microservice pipeline processing 45,000+ documents per day, reducing extraction latency by 38%.
- Deployed containerized services on AWS EKS using Docker and Kubernetes, achieving 99.95% uptime across 12 production microservices.
- Collaborated cross-functionally with product, design, and data science teams; mentored 4 junior engineers through weekly code reviews.
- Automated PostgreSQL query tuning and indexing, cutting p95 API response time from 420ms to 110ms.

Software Engineer | BrightPath Analytics (2019 - 2022)
- Built React dashboards and Node.js REST APIs serving 18,000+ active enterprise users.
- Implemented a Machine Learning skill-tagging prototype in Python that improved recruiter triage speed by 27%.

PROJECTS
OpenTelemetry Resume Parser
- Engineered a modular text extraction utility supporting PDF and DOCX formats with 100% unit test coverage.

EDUCATION
B.S. in Computer Science, University of California, Berkeley
"""

SAMPLE_2_TEXT = """Jordan Patel
jordan.patel@cloudmail.org | +1-312-555-0148 | Chicago, IL

SUMMARY
Backend & DevOps Engineer passionate about resilient distributed systems, clean APIs, and cross-functional teamwork.

SKILLS
Languages: Java, C#, C++, Python, SQL
Frameworks: Angular, Django
Databases: MySQL, PostgreSQL
Cloud & Tools: Azure, Docker, Kubernetes, Git

EXPERIENCE
Cloud Backend Engineer | FinCore Labs (2021 - Present)
- Designed and shipped Java and Python payment reconciliation services handling $12M+ in daily volume.
- Migrated legacy monoliths to Azure Kubernetes clusters, reducing infrastructure costs by 24%.
- Led incident root-cause investigations and communicated technical postmortems to executive stakeholders.

EDUCATION
M.S. in Software Engineering, Illinois Institute of Technology
"""

SAMPLE_3_TEXT = """Elena Gomez
elena.gomez@webstudio.io | (512) 555-0174 | Austin, TX

OBJECTIVE
Full-stack web developer specializing in PHP, JavaScript, React, HTML, CSS, and relational databases.

TECHNICAL SKILLS
PHP, JavaScript, HTML, CSS, React, Node.js, MySQL, Git, AWS

PROJECTS & EXPERIENCE
Web Developer | PixelForge Studio (2020 - Present)
- Developed 15+ responsive client web portals with React, PHP, and MySQL, increasing mobile conversion by 31%.
- Partnered with UX designers and clients in agile sprints to deliver accessible interfaces ahead of schedule.
- Resolved front-end performance bottlenecks, improving Lighthouse scores from 64 to 95.

EDUCATION
B.A. in Computer Information Systems, Texas State University
"""

SAMPLE_4_TEXT = """Liam O'Connor
liam.oconnor@systems.dev | +44 20 7946 0958 | London, UK

SUMMARY
Systems & Embedded Software Engineer focused on C, C++, Python, and automated CI/CD tooling.

SKILLS
C, C++, Python, SQL, PostgreSQL, Docker, Git, Machine Learning

EXPERIENCE
Systems Engineer | Apex Robotics (2021 - Present)
- Optimized real-time C++ telemetry ingestion pipelines, decreasing memory footprint by 29% across 200+ edge nodes.
- Built Python verification harnesses and Docker test environments adopted by 25 firmware engineers.
- Mentored interns and documented hardware-software integration protocols for distributed teams.

EDUCATION
B.Eng. in Electronic & Software Engineering, Imperial College London
"""


def write_pdf(path: Path, text: str) -> None:
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    y = height - 48
    c.setFont("Helvetica", 10)
    for line in text.strip().split("\n"):
        if y < 48:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = height - 48
        c.drawString(48, y, line[:105])
        y -= 14
    c.save()


def write_scanned_pdf(path: Path) -> None:
    """Create a valid PDF with a drawn rectangle graphic and zero extractable text layer."""
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setFillColorRGB(0.9, 0.9, 0.95)
    c.rect(72, 500, 460, 200, fill=1)
    c.save()


def write_docx(path: Path, text: str) -> None:
    doc = Document()
    for line in text.strip().split("\n"):
        doc.add_paragraph(line)
    doc.save(str(path))


def write_txt(path: Path, text: str) -> None:
    path.write_text(text.strip() + "\n", encoding="utf-8")


def generate_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_pdf(OUT_DIR / "maya_lin_resume.pdf", SAMPLE_1_TEXT)
    write_docx(OUT_DIR / "jordan_patel_resume.docx", SAMPLE_2_TEXT)
    write_txt(OUT_DIR / "elena_gomez_resume.txt", SAMPLE_3_TEXT)
    write_pdf(OUT_DIR / "liam_oconnor_resume.pdf", SAMPLE_4_TEXT)
    write_scanned_pdf(OUT_DIR / "scanned_no_text_sample.pdf")
    print(f"Sample resumes generated in {OUT_DIR}")


if __name__ == "__main__":
    generate_all()
