"""Generate tailored ENSA Berrechid (Hassan First University) documents (PDF + Markdown).

Combines real public information from https://www-ensab.uh1.ac.ma/ with logical,
consistent internal academic and campus policies for rich RAG Q&A coverage.

Run:
    uv run python scripts/generate_sample_docs.py
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fpdf import FPDF

RAW_DIR = Path("data/raw")


@dataclass
class DocSection:
    heading: str
    paragraphs: list[str]


@dataclass
class SchoolPDFDoc:
    filename: str
    title: str
    subtitle: str
    department: str
    doc_code: str
    effective_date: str
    sections: list[DocSection]


class EnsabPDF(FPDF):
    def __init__(self, doc: SchoolPDFDoc) -> None:
        super().__init__()
        self.doc_meta = doc
        self.set_auto_page_break(auto=True, margin=18)

    def header(self) -> None:
        self.set_font("Helvetica", "B", 8.5)
        self.set_text_color(80, 92, 110)
        self.cell(
            0,
            6,
            f"ENSA BERRECHID (UH1)  |  {self.doc_meta.department}  |  {self.doc_meta.doc_code}",
            align="L",
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.set_draw_color(195, 208, 224)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 128, 140)
        self.cell(
            0,
            8,
            f"Hassan First University - ENSA Berrechid  |  Effective: {self.doc_meta.effective_date}  |  Page {self.page_no()} of {{nb}}",
            align="C",
        )


ENSAB_PDFS: list[SchoolPDFDoc] = [
    SchoolPDFDoc(
        filename="ensab_programs_and_departments.pdf",
        title="ENSA Berrechid - Academic Programs, Tracks & Admissions",
        subtitle="National School of Applied Sciences of Berrechid | Hassan First University (UH1)",
        department="Academic Affairs & Training",
        doc_code="ENSAB-PRG-2026",
        effective_date="September 1, 2026",
        sections=[
            DocSection(
                heading="1. Institutional Overview",
                paragraphs=[
                    "The National School of Applied Sciences of Berrechid (ENSA Berrechid / ENSAB) is a Moroccan public state engineering school affiliated with Hassan First University of Settat (UH1). Located at Avenue de l'Universite, B.P. 218, Berrechid, Morocco, ENSA Berrechid trains State Engineers (Ingenieurs d'Etat) over a 5-year curriculum structured into a 2-year Integrated Preparatory Cycle and a 3-year Engineering Cycle.",
                    "ENSA Berrechid is led by Director Prof. Nadia Machkour. Its mission is to deliver high-level scientific, technical, and managerial education closely aligned with Morocco's industrial, digital, aeronautical, automotive, and energy sectors. Official portal: https://www-ensab.uh1.ac.ma.",
                ],
            ),
            DocSection(
                heading="2. Integrated Preparatory Cycle (API / CPI - Years 1 and 2)",
                paragraphs=[
                    "The Integrated Preparatory Cycle (Annees Preparatoires Integrees - API 1 and API 2, Semesters S1 to S4) spans the first two years after the Baccalaureate and is common to all incoming first-year students.",
                    "It consolidates foundational training in Mathematics, Physics, Chemistry, Computer Science, Engineering Fundamentals, and Languages & Communication, and introduces project-based learning through the Individualized Professional Project (PPI). At the end of API 2, students rank their preferred engineering tracks based on academic ranking and track capacity.",
                ],
            ),
            DocSection(
                heading="3. State Engineer Cycle (Cycle Ingenieur - Years 3 to 5)",
                paragraphs=[
                    "The 3-year Engineering Cycle (Semesters S5 to S10) allows students to specialize in one of ENSA Berrechid's engineering tracks (filieres):",
                    "- Computer Engineering (Genie Informatique - GI): Software engineering, distributed systems, computer networks, databases, web and mobile architectures, and applied AI.",
                    "- Information Systems & Big Data Engineering (Ingenierie des Systemes d'Information et Big Data - ISIBD): Big Data analytics, cloud computing, data engineering, machine learning, business intelligence, and enterprise information systems.",
                    "- Aeronautical Engineering (Ingenierie de l'Aeronautique - IA): Aerodynamics, propulsion, aircraft structures, composite materials, avionics, and embedded aeronautical systems.",
                    "- Mechatronics & Intelligent Systems Engineering (Genie Mecatronique et Systemes Intelligents - GMSI): Robotics, control systems, embedded electronics, industrial automation, and smart cyber-physical systems.",
                    "- Energy & Environmental Engineering (Genie Energetique et Environnement - GEE / GEER): Renewable energies, thermal and electrical energy efficiency, energy management, and environmental sustainability.",
                    "- Automotive & Digital Solutions (Automobile et Solutions Digitales - ASD): Modern automotive systems, connected vehicles, industrial digitalization, and embedded automotive software.",
                    "Beyond the State Engineer diploma, ENSA Berrechid also offers specialized Master programs (such as the Master in Artificial Intelligence and Applications) and Continuing Education tracks (Formation Continue), including Cybersecurity and Cloud Computing Engineering.",
                ],
            ),
            DocSection(
                heading="4. Teaching Departments & Admissions Pathways",
                paragraphs=[
                    "Teaching and research at ENSA Berrechid are organized into four academic departments: (1) Computer Engineering and Mathematics (Genie Informatique et Mathematique), (2) Electrical Engineering and Renewable Energies (Genie Electrique et Energies Renouvelables), (3) Industrial Systems Engineering (Genie des Systemes Industriels), and (4) Management and Communication (Gestion et Communication).",
                    "Admission to Year 1 (API 1) is open to Moroccan and international holders of a scientific or technical Baccalaureate via the national ENSA entrance exam (Concours Commun d'Acces aux ENSA) and pre-selection ranking.",
                    "Direct admission to Year 3 (1st year of the Engineering Cycle, Passerelle / CNC) is open via the Concours National Commun (CNC) for CPGE students, as well as via competitive file review and written/oral entrance exams for holders of a DUT, DEUG, DEUST, BTS, or scientific/technical Bachelor's degree (Licence). Direct entry into Year 4 is open selectively to holders of a relevant Licence or Master 1 degree.",
                ],
            ),
        ],
    ),
    SchoolPDFDoc(
        filename="ensab_academic_calendar_2026_2027.pdf",
        title="Academic Calendar 2026-2027",
        subtitle="Re-registration Windows, Semester Dates, Normal & Rattrapage Exam Sessions, and PFE Defenses",
        department="Office of Academic Affairs (Scolarite)",
        doc_code="ENSAB-CAL-2026",
        effective_date="September 1, 2026",
        sections=[
            DocSection(
                heading="1. Registration, Re-registration & Integration Week",
                paragraphs=[
                    "Online re-registration for returning ENSA Berrechid students opens on September 1, 2026 and closes on September 11, 2026 via the dedicated portal: https://www-ensab.uh1.ac.ma/Reinscription/login. Returning students must upload their current-year student insurance certificate and confirm their personal records.",
                    "In-person registration for newly admitted API 1 and 3rd-year (CNC / Passerelle) students runs from September 2 to September 10, 2026 at the Scolarite counter (Administration Building, Ground Floor).",
                    "Integration Week (Semaine d'Integration), co-organized with the Engineering Students Association (AEI), takes place from September 14 to September 18, 2026 to welcome new cohorts, introduce academic tracks, and present campus clubs.",
                ],
            ),
            DocSection(
                heading="2. Autumn Semester 2026-2027 (S1, S3, S5, S7, S9)",
                paragraphs=[
                    "Autumn Semester classes begin on Monday, September 21, 2026 across both the Integrated Preparatory Cycle (API 1-2) and the Engineering Cycle (Years 3-5).",
                    "Midterm continuous assessments (Controles Continus - CC1) take place during the week of November 9 to November 14, 2026. The deadline for submitting justified absence documents or track-transfer appeals for the semester is October 2, 2026.",
                    "Autumn classes end on Saturday, January 2, 2027. Normal Session Final Examinations (Session Normale) run from Monday, January 4 through Saturday, January 16, 2027.",
                    "Deliberation results for the Autumn Normal Session are published on the student portal and official notice boards by Thursday, January 21, 2027. The Autumn Resit Session (Session de Rattrapage) runs from Monday, January 25 through Saturday, January 30, 2027.",
                ],
            ),
            DocSection(
                heading="3. Spring Semester 2027 (S2, S4, S6, S8, S10) & PFE Defenses",
                paragraphs=[
                    "Spring Semester classes begin on Monday, February 8, 2027 for S2, S4, S6, and S8 students. Fifth-year students (Semester 10 - S10) begin their mandatory End-of-Studies Project (PFE) internship between February 1 and February 15, 2027.",
                    "Spring Break runs from March 29 to April 4, 2027. Spring Midterm continuous assessments run from April 12 to April 17, 2027.",
                    "Spring classes end on Saturday, May 29, 2027. Spring Normal Session Final Examinations take place from Monday, June 7 through Saturday, June 19, 2027. The Spring Resit Session (Rattrapage) runs from Monday, June 28 through Saturday, July 3, 2027.",
                    "Fifth-year PFE final reports must be deposited with the Internship Office (ensa.stages@uhp.ac.ma) no later than June 15, 2027. Official PFE jury defenses (Soutenances PFE) take place between June 21 and July 2, 2027.",
                    "Annual campus closures follow official Moroccan national and university holidays, including Independence Manifesto Day (January 11), Labour Day (May 1), Throne Day (July 30), and Islamic holidays (Eid al-Fitr, Eid al-Adha, Islamic New Year, and Mawlid) according to official lunar announcements.",
                ],
            ),
        ],
    ),
    SchoolPDFDoc(
        filename="ensab_academic_regulations.pdf",
        title="Internal Academic Regulations & Assessment Policy",
        subtitle="CNPN /20 Grading, Module Validation, Rattrapage, Attendance, Ajournement & AI Policy",
        department="Academic Council & Scolarite",
        doc_code="ENSAB-REG-2026",
        effective_date="September 1, 2026",
        sections=[
            DocSection(
                heading="1. Grading Scale (/20) & Module Validation (CNPN Standards)",
                paragraphs=[
                    "ENSA Berrechid evaluates student performance on the Moroccan 20-point scale (/20) in accordance with the National Pedagogical Standards (Cahiers des Normes Pedagogiques Nationales - CNPN). Each module combines Continuous Assessment (CC - quizzes, labs, projects, typically 30%-40%) and a Final Written Exam (60%-70%).",
                    "Integrated Preparatory Cycle (API 1 & API 2): A module is validated directly with a weighted average of at least 10/20 (Valide - V). A semester is validated if the semester average is at least 10/20 with no module score below the eliminatory floor (note eliminatoire) of 6/20; modules between 6/20 and 9.99/20 may be validated by compensation (Valide par Compensation - VC).",
                    "Engineering Cycle (Years 3 to 5, S5-S10): A module is validated directly with a weighted average of at least 12/20 (V). A semester is validated if the overall semester average is at least 12/20 and no module falls below the eliminatory floor of 8/20 (modules between 8/20 and 11.99/20 are validated by compensation when the semester average reaches 12/20).",
                    "Academic Honors (Mentions) on the State Engineer Diploma: Passable (12.00-12.99), Assez Bien (13.00-13.99), Bien (14.00-15.99), and Tres Bien (16.00 and above).",
                ],
            ),
            DocSection(
                heading="2. Resit Session (Rattrapage) & Repeating Students (Ajournement)",
                paragraphs=[
                    "Students who do not validate one or more modules during the Normal Session are automatically eligible for the Resit Session (Session de Rattrapage), provided they were not excluded for disciplinary reasons or excessive absences.",
                    "In the Rattrapage session, the student retakes the exam for the non-validated module element(s). The highest score between the Normal Session and the Rattrapage Session is kept, capped at the validation threshold (10/20 in API or 12/20 in the Engineering Cycle) unless otherwise specified by the pedagogical committee. Detailed Rattrapage schedules are posted under Actualites / Espace Etudiant on https://www-ensab.uh1.ac.ma.",
                    "Repeating a Year (Ajournement): Students who do not satisfy annual progression requirements are declared 'Ajourne'. Repeating is permitted at most once during the 2-year Preparatory Cycle and once during the 3-year Engineering Cycle. Ajourne students must submit an approved Re-registration Request Form (Form SCO-04, signed by the track coordinator and administration) at the Scolarite counter before the re-registration deadline.",
                ],
            ),
            DocSection(
                heading="3. Attendance Policy, Medical Justifications & Exam Conduct",
                paragraphs=[
                    "Attendance is strictly mandatory for all lectures (CM), tutorials (TD), practical lab sessions (TP), and continuous assessments. Any absence from a TP lab or evaluated session without valid justification results in a 0/20 for that component.",
                    "Accumulating more than 3 unjustified absences in a single module (or exceeding 20% of scheduled sessions) may result in a warning from the Department Head and exclusion from the Normal Session (automatic referral to Rattrapage or disciplinary council).",
                    "Justified Absences: Medical certificates (signed by a licensed physician) or official family emergency documents must be deposited at the Scolarite counter within 48 business hours of returning to campus. Late medical certificates submitted after exam results are published are not accepted.",
                ],
            ),
            DocSection(
                heading="4. Academic Integrity & Generative AI Usage Policy",
                paragraphs=[
                    "Plagiarism, cheating during examinations (including unauthorized smartphones, smartwatches, or notes), fabrication of experimental lab data, and copying code or PFE reports are severe offenses adjudicated by the ENSA Berrechid Disciplinary Council (Conseil de Discipline). Sanctions range from a 0/20 grade and cancellation of the exam session to temporary or permanent expulsion.",
                    "Generative AI Policy (Circular ENSAB-AI-2026): For engineering projects, PFA, and PFE reports, students may use Generative AI tools (such as LLMs or code assistants) for brainstorming, debugging, or language polishing ONLY when authorized by the supervisor and explicitly disclosed in a 'Tools & Methodology' statement. Submitting unverified AI-generated text, fabricated references, or undisclosed AI code as original work constitutes plagiarism and is checked using anti-plagiarism software prior to PFE defense.",
                ],
            ),
        ],
    ),
    SchoolPDFDoc(
        filename="ensab_internships_and_pfe_guide.pdf",
        title="Internships (Stages) & End-of-Studies Project (PFE) Guide",
        subtitle="Mandatory Engineering Internships, Convention de Stage Workflow, and S10 PFE Defense Rules",
        department="Internship & Corporate Relations Office",
        doc_code="ENSAB-STG-2026",
        effective_date="September 1, 2026",
        sections=[
            DocSection(
                heading="1. Mandatory Internship Progression Across the Engineering Cycle",
                paragraphs=[
                    "Industrial immersion is a core requirement of the State Engineer curriculum at ENSA Berrechid, coordinated by the Internship Office (ensa.stages@uhp.ac.ma). Students complete three mandatory internships:",
                    "- Initiation Internship (Stage d'Initiation - Year 3 / 1st Year Engineering): Minimum 4 weeks during July-August. Introduces students to corporate organization, engineering workplace culture, and technical workflows. Assessed via a short technical report.",
                    "- Application / Technical Internship (Stage d'Application / PFA - Year 4 / 2nd Year Engineering): 6 to 8 weeks during July-August. Focuses on solving a concrete engineering problem within the student's specialization (GI, ISIBD, IA, GMSI, GEE, or ASD). Assessed via a written report and an oral presentation in September.",
                    "- End-of-Studies Project (Projet de Fin d'Etudes - PFE, Year 5 / Semester 10): Mandatory full-time capstone project lasting a minimum of 4 months (16 weeks) and up to 6 months in an industrial company, consulting firm, or accredited research laboratory (such as LAMSAD or LISA).",
                ],
            ),
            DocSection(
                heading="2. Convention de Stage & Administrative Approval Workflow",
                paragraphs=[
                    "No student is allowed to start an internship without a fully signed Internship Agreement (Convention de Stage - Form STG-01) and valid student insurance coverage.",
                    "Procedure: (1) Download Form STG-01 from the ENSA Berrechid student portal and fill in host company details, internship dates, subject title, and company supervisor. (2) Obtain approval from the track coordinator (Chef de Filiere) to verify alignment with your engineering track. (3) Submit 3 printed copies plus proof of current-year insurance to the Internship Office at least 10 business days before the start date. (4) Return one countersigned original copy to ensa.stages@uhp.ac.ma once signed by the host organization.",
                    "International internships (e.g., in France, Belgium, Canada, or Germany) are encouraged and follow the same Convention de Stage validation workflow, with an additional travel insurance certificate required before departure.",
                ],
            ),
            DocSection(
                heading="3. PFE Supervision, Submission Dossier & Defense Jury",
                paragraphs=[
                    "Every 5th-year PFE student is jointly supervised by an internal Academic Supervisor (Encadrant Academique from ENSA Berrechid) and an external Industrial Supervisor (Encadrant Entreprise). Students must submit a mid-term progress checkpoint report after Week 8.",
                    "Required PFE Final Submission Dossier (due before the official June deadline via the Internship Office / ensa.stages@uhp.ac.ma):",
                    "- Three (3) bound printed copies of the PFE report (plus PDF upload for plagiarism check), signed on the approval page by both the academic and industrial supervisors.",
                    "- Original fully signed Convention de Stage.",
                    "- Official Internship Completion Certificate (Attestation de Stage) issued on company letterhead.",
                    "- Sealed Company Evaluation Sheet (Fiche d'Appreciation de l'Entreprise) graded by the industrial supervisor.",
                    "PFE Defense & Grading: The defense (Soutenance) lasts 45 minutes (20 minutes presentation + 25 minutes Q&A with a jury of at least 3 members including president, examiner, and supervisor). Final PFE score (/20) combines: Industrial Supervisor evaluation (30%), Academic Report quality & originality (35%), and Oral Defense & technical mastery (35%). A minimum score of 12/20 is required to validate Semester 10 and graduate.",
                ],
            ),
        ],
    ),
    SchoolPDFDoc(
        filename="ensab_research_and_international.pdf",
        title="Research Laboratories, Doctoral Studies & International Mobility",
        subtitle="LAMSAD & LISA Laboratories, HENALLUX Double-Degree Program, and Global Partnerships",
        department="Research & International Cooperation",
        doc_code="ENSAB-RCH-2026",
        effective_date="September 1, 2026",
        sections=[
            DocSection(
                heading="1. Accredited Research Laboratories at ENSA Berrechid",
                paragraphs=[
                    "Scientific research at ENSA Berrechid is anchored by two multidisciplinary research laboratories accredited under Hassan First University (UH1):",
                    "- LAMSAD (Laboratoire d'Analyse et Modelisation des Systemes et Aide a la Decision), directed by Prof. Boujemaa Achchab. Key research axes include applied mathematics and interactions, modeling of complex systems, data science and artificial intelligence, optimization, and decision-support management.",
                    "- LISA (Laboratoire Interdisciplinaire des Sciences Appliquees), directed by Prof. Taoufiq Mouhib. Key research axes include materials science and engineering, electrical and mechanical energy processing, renewable energy systems, intelligent embedded systems, and organizational performance.",
                    "Engineering students (especially in Years 4 and 5) may conduct research-oriented PFA or PFE projects inside LAMSAD or LISA and co-author conference or journal papers with faculty members. Graduates holding the State Engineer Diploma (or Master's degree) can apply to the Doctoral Studies Center (CEDoc) of Hassan First University.",
                ],
            ),
            DocSection(
                heading="2. Double-Degree Programs (Bi-Diplomation) & HENALLUX Partnership",
                paragraphs=[
                    "ENSA Berrechid actively develops international academic mobility and double-degree (bi-diplomation) pathways with European partner institutions so engineering students can graduate with both the Moroccan State Engineer Diploma and an accredited European engineering/master degree.",
                    "Flagship Partnership - HENALLUX (Haute Ecole de Namur-Liege-Luxembourg, Belgium): ENSA Berrechid maintains a double-degree agreement with HENALLUX covering engineering tracks including Aeronautical Engineering (IA), Energy & Environmental Engineering (GEE), and Mechatronics & Intelligent Systems (GMSI).",
                    "Additional mobility opportunities include semester exchanges, Erasmus+ grants, and final-year PFE research placements with partner schools and universities in France, Belgium, and Spain.",
                ],
            ),
            DocSection(
                heading="3. Mobility Eligibility & Application Process",
                paragraphs=[
                    "To apply for a double-degree or semester exchange program, students must generally have validated all previous semesters without repeating (no Ajournement), rank in the top 25% of their engineering track (typically semester average >= 13.5/20), and hold verified language proficiency (B2 level in French and/or English depending on the host university).",
                    "Calls for international mobility applications open each year in February-March through the International Cooperation Office. Required documents include transcripts from S1 onward, CV, motivation letter, recommendation letter from the track coordinator, and language test results. Selection is performed by a joint ENSA Berrechid - Partner University committee.",
                ],
            ),
        ],
    ),
    SchoolPDFDoc(
        filename="ensab_campus_services_and_it.pdf",
        title="Registration Fees, Minhaty Scholarships, Library & Campus IT Services",
        subtitle="Public Tuition Status, Insurance, Library Access, Wi-Fi, ENT/Moodle, and Student Support",
        department="Student Services, Library & IT",
        doc_code="ENSAB-SVC-2026",
        effective_date="September 1, 2026",
        sections=[
            DocSection(
                heading="1. Tuition-Free Public Education, Insurance & Minhaty Scholarships",
                paragraphs=[
                    "As a Moroccan public higher-education institution under Hassan First University, ENSA Berrechid charges zero tuition fees (0 MAD) for initial State Engineer cycle students (API 1-2 and Engineering Years 3-5). Continuing Education (Formation Continue) programs carry separate program fees set annually by UH1.",
                    "Mandatory Annual Student Insurance: Every enrolled student must submit a valid annual academic insurance certificate (via partner providers such as Sicarem or MAMDA-MCMA, typically 60 to 100 MAD per academic year) during registration or online re-registration at https://www-ensab.uh1.ac.ma/Reinscription/login.",
                    "Minhaty National Scholarship: Eligible Moroccan students receive the state higher-education scholarship managed through the national Minhaty platform and monitored via Hassan First University's social affairs office. Scholarship payments are disbursed in three trimesters per academic year upon confirmation of active enrollment by ENSA Berrechid Scolarite.",
                    "Student Health Coverage (AMO Etudiants): Enrolled students not covered under a parent's health plan can register for Morocco's public student health insurance (AMO) through the university social affairs desk.",
                ],
            ),
            DocSection(
                heading="2. Campus Library & Study Spaces",
                paragraphs=[
                    "The ENSA Berrechid Library (Bibliotheque Universitaire - Main Academic Block, 1st Floor) holds engineering textbooks, past PFE reports, scientific journals, and quiet reading rooms.",
                    "Library Hours: Monday through Friday from 08:30 to 18:00, and Saturday from 09:00 to 13:00. During Normal and Rattrapage Examination periods, reading room hours extend until 20:00 Monday through Friday.",
                    "Borrowing Rules: Students with a valid ENSA Berrechid Student ID Card may borrow up to 3 books for 14 calendar days (renewable once for 7 days if not reserved). Past PFE reports and reference manuals are available for on-site consultation only. Students also have remote access to Hassan First University's licensed digital libraries (IEEE Xplore, ScienceDirect, SpringerLink) using their institutional credentials.",
                ],
            ),
            DocSection(
                heading="3. Campus IT Services, Wi-Fi, E-Learning & Software Licenses",
                paragraphs=[
                    "Institutional Email & ENT: Every enrolled student is assigned a Hassan First University email address (firstname.lastname@uhp.ac.ma / @uh1.ac.ma) providing access to the Digital Workspace (ENT), the ENSA Berrechid Moodle e-learning platform (course slides, TP lab assignments, project submissions), and Microsoft 365 Education (Word, Excel, PowerPoint, Teams, 1 TB OneDrive).",
                    "Campus Wireless Networks: Students connect to 'ENSAB-Campus' or 'EduRoam' using their institutional email credentials. Specialized engineering computing labs (Block B, Rooms B101-B106) provide Linux/Windows workstations equipped with Python, MATLAB, CATIA/SolidWorks (for IA/GMSI/ASD), Packet Tracer, and GPU nodes for AI/Big Data labs.",
                    "Free Student Software Licenses: With their institutional email, ENSA Berrechid students get free access to Microsoft 365, JetBrains Educational Pack (PyCharm Pro, IntelliJ IDEA), GitHub Student Developer Pack, MATLAB Campus-Wide access, and Autodesk Education tools.",
                    "IT Support Desk: Located in Block B, Room B04 (Monday-Friday 09:00-16:30; it.support@ensab.uh1.ac.ma) for institutional email resets, Moodle login issues, and lab workstation support.",
                ],
            ),
        ],
    ),
]

ENSAB_FAQ_MD = """# ENSA Berrechid (UH1) - Quick Student FAQ & Campus Life

**Institution:** National School of Applied Sciences of Berrechid (ENSA Berrechid / ENSAB) - Hassan First University (UH1)
**Document Code:** ENSAB-FAQ-2026
**Last Updated:** September 2026

## Official Address & Contact Directory
- **Address:** Avenue de l'Universite, B.P. 218, Berrechid, Morocco
- **Phone:** +212 5-22-32-47-58
- **Fax:** +212 5-22-53-45-30
- **Official Website:** https://www-ensab.uh1.ac.ma
- **Online Re-registration Portal:** https://www-ensab.uh1.ac.ma/Reinscription/login
- **Academic & Student Affairs (Scolarite):** ensa.etudes@uhp.ac.ma / ensa.scolarite@uhp.ac.ma
- **Internships & PFE Office:** ensa.stages@uhp.ac.ma
- **Scolarite Counter Hours:** Monday to Friday, 09:00-12:00 and 14:00-16:00 (closed weekends and public holidays).

## Requesting Enrollment Certificates (Attestation de Scolarite) & Transcripts
Students can request an official Attestation de Scolarite, Releve de Notes (official transcript), or Attestation de Reussite at the Scolarite counter or via the student portal request form. Standard processing time is 48 business hours (2 working days), free of charge. Always bring your ENSA Berrechid Student ID Card when picking up official documents.

## Lost Student ID Card
If you lose your ENSA Berrechid Student ID Card, report it immediately to the Scolarite counter (Administration Building, Ground Floor) with a copy of your National ID Card (CIN) or passport and one passport photo. A replacement card is issued within 5 business days (a declaration of loss from local authorities is requested for replacement).

## Student Association (AEI), Clubs & Forum ENSA Berrechid-Entreprises
Student life at ENSA Berrechid is coordinated by the Engineering Students Association (Association des Etudiants Ingenieurs - AEI) alongside active technical, entrepreneurial, cultural, and sports clubs (including Computer Science & AI Club, Robotics & Mechatronics Club, Aeronautics Club, Enactus ENSAB, and Sports & Arts Clubs). Flagship annual events include Integration Week (Semaine d'Integration in September), hackathons and coding competitions, Open Days, and the annual Forum ENSA Berrechid-Entreprises (typically held in November/December) connecting students directly with Moroccan and multinational recruiters for PFA and PFE internships.

## Campus Access, Transport & Housing in Berrechid
ENSA Berrechid is located along Avenue de l'Universite in Berrechid, roughly 10 minutes by taxi or local bus from the Berrechid ONCF Train Station (offering frequent direct TNR trains to Casablanca in ~40 minutes and Settat in ~25 minutes). Free on-campus student parking is available near the main gate with a valid student ID. For housing, students can apply to ONOUSC public university residences (Cite Universitaire in Settat/Casablanca corridor) or rent private student apartments in Berrechid near the campus (many students share rentals coordinated through AEI welcome groups before September).
"""


def render_pdf(doc: SchoolPDFDoc, output_path: Path) -> None:
    pdf = EnsabPDF(doc)
    pdf.alias_nb_pages()
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 17)
    pdf.set_text_color(18, 44, 84)
    pdf.multi_cell(pdf.epw, 9, doc.title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "I", 10.5)
    pdf.set_text_color(85, 95, 110)
    pdf.multi_cell(pdf.epw, 6, doc.subtitle, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    for section in doc.sections:
        pdf.set_font("Helvetica", "B", 12.5)
        pdf.set_text_color(24, 66, 122)
        pdf.multi_cell(pdf.epw, 8, section.heading, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

        pdf.set_font("Helvetica", "", 10.2)
        pdf.set_text_color(30, 34, 40)
        for paragraph in section.paragraphs:
            pdf.multi_cell(pdf.epw, 5.8, paragraph, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2.2)
        pdf.ln(2)

    pdf.output(str(output_path))


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    # Clean out old sample docs so only ENSA Berrechid docs remain
    for old_file in RAW_DIR.iterdir():
        if old_file.is_file() and old_file.suffix.lower() in {".pdf", ".md", ".txt"}:
            old_file.unlink()

    for doc in ENSAB_PDFS:
        out_file = RAW_DIR / doc.filename
        render_pdf(doc, out_file)
        print(f"Generated PDF: {out_file}")

    md_path = RAW_DIR / "ensab_student_life_and_faq.md"
    md_path.write_text(ENSAB_FAQ_MD.strip() + "\n", encoding="utf-8")
    print(f"Generated Markdown: {md_path}")
    print(f"\nTotal ENSA Berrechid documents ready in {RAW_DIR.resolve()}: {len(ENSAB_PDFS) + 1}")


if __name__ == "__main__":
    main()
