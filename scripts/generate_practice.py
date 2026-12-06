"""Build a separate English practice collection for a wholly fictional college."""

from pathlib import Path

from fpdf import FPDF

ROOT = Path(__file__).resolve().parents[1] / "data/ensab/practice"
# Each bulletin stands alone. The overlapping years and exceptions exercise follow-up questions.
BULLETINS = [
    (
        "placements",
        "Final internship eligibility",
        "2026-27",
        "Before accepting an offer",
        "Final-year students need a placement lasting at least 16 weeks. Part-time placements count only if the programme chair approves an equivalent schedule in writing.",
        "Before your first day",
        "Send the signed host agreement, supervisor details and proof of insurance to placements@example.invalid ten working days before starting. A verbal offer alone cannot activate insurance.",
        "Finishing the placement",
        "Keep a weekly log and request a signed supervisor assessment. The separate defence bulletin sets the report deadline.",
    ),
    (
        "defence",
        "Project report and defence",
        "2026-27",
        "June defence round",
        "Upload a searchable PDF report, weekly internship log and signed supervisor assessment by 17:00 on 4 June 2027. Defences run from 14 to 18 June.",
        "Confidential reports",
        "Submit a redacted public abstract and arrange a restricted copy with the project office before the same deadline. Confidentiality does not waive the assessment.",
        "Presentation format",
        "Allow 15 minutes for the presentation and 10 for questions. A late submission moves to the September round unless the chair grants an exception.",
    ),
    (
        "marking",
        "Module marks and resits",
        "2026-27",
        "Calculating a mark",
        "Coursework contributes 40 percent and the written exam contributes 60 percent. A module passes at 10 out of 20 provided the exam mark is at least 6.",
        "Worked example",
        "Coursework of 18 and an exam of 5 give a weighted mark of 10.2. The exam minimum still prevents a pass.",
        "Second attempt",
        "The resit replaces the exam mark even if lower. Coursework carries over. Project-only modules use a separate rubric.",
    ),
    (
        "review",
        "Requesting a mark review",
        "2026-27",
        "When to apply",
        "Within three working days of publication, send your module code, assessment date and specific concern to reviews@example.invalid. Count from the next working day.",
        "What can change",
        "The panel checks omitted answers, arithmetic and transcription. A corrected result may rise or fall. Disagreement with academic judgment alone is outside the procedure.",
        "While waiting",
        "Attend any scheduled resit unless the examinations office confirms an exemption in writing.",
    ),
    (
        "absence",
        "Missing an examination",
        "2026-27",
        "Notify the office",
        "Report the missed paper through the student portal within 48 hours. Include the module code and examination date. A message to a lecturer alone is insufficient.",
        "Evidence",
        "Upload supporting documentation within five working days. If hospitalisation prevents filing, a representative may open the case.",
        "Decision",
        "An approved absence gives a deferred first attempt. An ordinary resit is recorded separately. Keep the case number until results appear.",
    ),
    (
        "grant-old",
        "Travel grant applications",
        "2025-26 / archived",
        "Previous round",
        "Applications closed on 12 February 2026. The maximum award was 900 credits for one conference trip.",
        "Eligibility",
        "Only final-year students presenting an accepted paper could apply. A supervisor letter and acceptance notice were required.",
        "Expiry",
        "These conditions applied only to travel ending before 31 August 2026. Consult the next call for later travel.",
    ),
    (
        "grant",
        "Travel grant applications",
        "2026-27",
        "Current round",
        "Apply by 18 February 2027 for up to 1200 credits toward one conference trip ending by 31 August 2027.",
        "Who qualifies",
        "Students in either of the last two years may present an accepted poster or paper. Attach acceptance, a budget and supervisor approval.",
        "Payment",
        "Keep receipts and submit an attendance certificate within ten working days of returning. The award reimburses eligible expenses up to the approved ceiling.",
    ),
    (
        "library",
        "Library borrowing and renewals",
        "2026-27",
        "Ordinary loans",
        "Borrow up to four books for 14 calendar days. Renew once for seven days in the catalogue before the due date, provided nobody has reserved the book.",
        "Short loans",
        "Reserve textbooks are due the next opening day at noon. Reference copies remain in the reading room.",
        "Overdue items",
        "Borrowing pauses until overdue items are returned. Ask the desk for a replacement assessment if a book is lost.",
    ),
    (
        "laptops",
        "Laptop loans for coursework",
        "2026-27",
        "Collection",
        "Reserve one laptop through the library portal. Collect it with a student card by 16:00 on the selected day or the reservation expires.",
        "Loan period",
        "Return the laptop and charger within 72 hours. Book renewal rules do not apply. A student with overdue library items cannot collect a device.",
        "Your files",
        "Copy work to personal storage before returning the device. Staff erase local files between borrowers.",
    ),
    (
        "exchange",
        "Exchange semester nominations",
        "2026-27",
        "Spring mobility",
        "Submit a transcript, a proposed learning agreement and proof of B2 English by 8 October 2026. Nomination does not guarantee admission by the host.",
        "Credit transfer",
        "Obtain both coordinators' signatures before departure. If a class is cancelled, request a revised agreement within 14 days of arrival.",
        "After returning",
        "Send the host transcript to mobility@example.invalid. Only approved substitutions count toward the home degree.",
    ),
    (
        "transcripts",
        "Ordering an academic transcript",
        "2026-27",
        "Digital copy",
        "Select Records in the portal and choose a semester or the complete record. Signed digital copies normally take two working days.",
        "Sealed copy",
        "Allow five working days. Collect at the records desk with identification or nominate a proxy with signed authorisation.",
        "Corrections",
        "Report a spelling error to records@example.invalid with the request number. Disputed assessment marks follow the mark review procedure.",
    ),
    (
        "rooms",
        "Group study room bookings",
        "2026-27",
        "Reservations",
        "Groups of three to six may book a room up to seven days ahead. Each group has a two-hour daily limit.",
        "Check-in",
        "The organiser must check in at the desk within 15 minutes of the start. Unclaimed rooms are released to the waiting list.",
        "Accessible spaces",
        "Room Cedar has an adjustable table. Request it in the booking form. Cancel unused reservations through the same portal.",
    ),
]


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    for number, (slug, title, year, *sections) in enumerate(BULLETINS, 1):
        pdf = FPDF()
        pdf.set_title(f"FICTIONAL | {title} | {year}")
        pdf.set_margins(22, 20, 22)
        pdf.add_page()
        pdf.set_fill_color(255, 231, 190)
        pdf.set_text_color(106, 49, 8)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 13, "FICTIONAL PRACTICE   /   NO OFFICIAL STATUS", align="C", fill=True)
        pdf.set_xy(22, 49)
        pdf.set_text_color(14, 100, 106)
        pdf.cell(0, 7, f"NORTH QUAY COLLEGE   /   {year}   /   {number:02}")
        pdf.set_xy(22, 62)
        pdf.set_text_color(20, 43, 68)
        pdf.set_font("Helvetica", "B", 23)
        pdf.multi_cell(0, 11, title)
        for heading, body in zip(sections[::2], sections[1::2], strict=True):
            pdf.ln(12)
            pdf.set_font("Helvetica", "B", 14)
            pdf.multi_cell(0, 8, heading, new_x="LMARGIN")
            pdf.set_font("Helvetica", size=12)
            pdf.multi_cell(0, 7, body, new_x="LMARGIN")
        pdf.set_y(258)
        pdf.set_font("Helvetica", size=10)
        pdf.cell(0, 8, "Invented for chatbot practice. No affiliation with ENSA Berrechid.")
        if pdf.page_no() != 1:
            raise ValueError(f"Check the layout of {slug}")
        pdf.output(ROOT / f"fictional-{slug}.pdf")


if __name__ == "__main__":
    main()
