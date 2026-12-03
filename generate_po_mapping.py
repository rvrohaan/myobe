import os
import re
import json
import sys
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ── PO definitions (standard, 12 POs) ─────────────────────────────────────────

POS = [
    ("PO1",  "Engineering Knowledge",
     "Apply knowledge of mathematics, science, engineering fundamentals, and specialization "
     "to solve complex engineering problems. "
     "1=Understands concepts; 2=Applies formulas/principles; 3=Solves complex problems independently."),

    ("PO2",  "Problem Analysis",
     "Identify, formulate, review research literature, and analyze complex engineering problems "
     "reaching substantiated conclusions using first principles. "
     "1=Identifies/states problem; 2=Analyzes and formulates; 3=Models, validates, reaches conclusions."),

    ("PO3",  "Design/Development of Solutions",
     "Design solutions for complex engineering problems and design system components or processes "
     "meeting specified needs with consideration for health, safety, and environment. "
     "1=Understands design process; 2=Develops partial solution; 3=Complete, validated design."),

    ("PO4",  "Conduct Investigations",
     "Use research-based knowledge including design of experiments, analysis and interpretation of data, "
     "and synthesis of information to provide valid conclusions. "
     "1=Observes/records experiments; 2=Conducts and analyses experiments; 3=Designs experiments and interprets results."),

    ("PO5",  "Modern Tool Usage",
     "Create, select, and apply appropriate techniques, resources, and modern engineering/IT tools "
     "including prediction and modelling, with understanding of limitations. "
     "1=Uses given tools; 2=Applies and adapts tools; 3=Selects, creates, and validates tools."),

    ("PO6",  "The Engineer and Society",
     "Apply reasoning to assess societal, health, safety, legal and cultural issues and responsibilities "
     "relevant to professional engineering practice. "
     "1=Awareness of societal issues; 2=Analyzes impacts; 3=Evaluates and proposes responsible solutions."),

    ("PO7",  "Environment and Sustainability",
     "Understand the impact of engineering solutions in societal and environmental contexts; "
     "demonstrate knowledge of and need for sustainable development. "
     "1=Understands impact; 2=Analyzes impact; 3=Designs sustainable solutions."),

    ("PO8",  "Ethics",
     "Apply ethical principles and commit to professional ethics, responsibilities, and norms of "
     "engineering practice. "
     "1=Awareness of ethics; 2=Applies ethical reasoning; 3=Evaluates and advocates ethical practice."),

    ("PO9",  "Individual and Team Work",
     "Function effectively as an individual, and as a member or leader in diverse and "
     "multidisciplinary teams. "
     "1=Participates in team activities; 2=Contributes and collaborates; 3=Leads and manages teams."),

    ("PO10", "Communication",
     "Communicate effectively on complex engineering activities — write reports, design documentation, "
     "make presentations, and give/receive clear instructions. "
     "1=Aware of communication requirements; 2=Communicates adequately; 3=Communicates proficiently in multiple modes."),

    ("PO11", "Project Management and Finance",
     "Demonstrate knowledge of engineering and management principles; apply to manage projects "
     "and in multidisciplinary environments. "
     "1=Aware of project management concepts; 2=Applies management principles; 3=Plans and manages projects."),

    ("PO12", "Life-long Learning",
     "Recognize the need for, and have the ability to engage in independent and life-long learning "
     "in the broadest context of technological change. "
     "1=Aware of need for continuous learning; 2=Identifies learning needs and pursues them; 3=Demonstrates self-directed, reflective learning."),
]

PO_KEYS = [p[0] for p in POS]   # ["PO1", ..., "PO12"]


# A PO key can sit behind a flattened table-column label when a PDF is
# extracted, e.g. "Program  Outcome  PO1: To build ...". Such a prefix is
# accepted only when it is short, label-like, and a ':' follows the key.
_PO_LABEL_PREFIX = re.compile(r"^[A-Za-z()/&,.\-\s]{0,45}$")

# A run of bare keys is the header row of a mapping grid, not a definition,
# e.g. "PSO1  PSO2  PSO3  PSO4".
_PO_KEY_ROW = re.compile(r"^(?:P[S]?O\s*\d+[\s,;:/|\-]*){2,}$", re.IGNORECASE)

_PO_KEY = re.compile(r"(P[S]?O\s*\d+)\b([\s:.\-–\)]*)", re.IGNORECASE)

_PO_MAX_CONT_LINES = 8     # safety stop: a statement is never a whole page
_PO_MAX_CHARS      = 700

# A wrapped line can carry the rest of the flattened label column in front of
# it, e.g. "(PO)                     data science principles ...". Such a
# fragment is short, label-like, separated by a wide gap, and carries a capital
# or a bracket, which keeps ordinary words like "and" from being stripped.
_PO_LABEL_GUTTER = re.compile(
    r"^\s*([A-Za-z()/&.\-]+(?:\s[A-Za-z()/&.\-]+)*)\s{3,}(\S.*)$")

_PO_WIDE_GAP = re.compile(r"\s{3,}")


def _po_orphan(line: str) -> str:
    """An unfinished prose line that a key on the next line may claim.

    Some tables print the first line of a statement before the cell holding
    its key, so the key arrives with nothing after it.
    """
    if (len(line.split()) >= 4
            and not _PO_KEY.search(line)
            and not line.rstrip().endswith((".", ";", "!", "?"))):
        return line
    return ""


def _po_strip_gutter(raw_line: str, line: str) -> str:
    """Drop a flattened label column from the front of a wrapped line.

    Justified text also has wide gaps, so the fragment is only removed when
    the remainder has none - in "Exhibit    professional    ethics," every
    gap is justification and "Exhibit" is part of the sentence.
    """
    m = _PO_LABEL_GUTTER.match(raw_line)
    if not m:
        return line
    frag, rest = m.group(1), m.group(2)
    if len(frag) > 24 or not re.search(r"[A-Z(]", frag):
        return line
    if _PO_WIDE_GAP.search(rest):
        return line
    return rest.strip()


def parse_pos_from_text(text: str) -> list:
    """Parse an uploaded Programme Outcome document into [{key, name, desc}, ...].

    Recognises one PO (or PSO) per entry, e.g.:
        PO1: Engineering Knowledge - Apply knowledge of mathematics...
        PSO2  Domain Expertise: Demonstrate ...
        PO 10 - Communication

    A statement may wrap over several lines, as it does in a university
    syllabus extracted from PDF; the wrapped lines are folded back into the
    statement. A key preceded only by a short table label on the same line
    ("Program  Outcome  PO1: ...") still counts as a definition, while a row
    of bare keys taken from a mapping grid does not. Where a table column
    pushes the opening line of a statement out ahead of its own key, as in
    "...concepts that are required / Program Specific  PSO1: / to solve
    complex problems.", that orphaned line is taken back.

    The text after the key is split into a short name and a longer
    description on the first ':' or spaced dash, or where the key line holds
    only a short title and the body follows underneath. Duplicate keys keep
    their first definition.
    """
    if not text:
        return []

    entries = []      # [[key, statement, cont_count, first_line_len], ...]
    current = None
    orphan  = ""      # last prose line that belonged to no statement
    blanks  = 0

    for raw_line in text.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip().lstrip("|").strip()
        line = re.sub(r"^[\-\*•\.\)\s]+", "", line)   # bullets/numbering noise

        if not line:
            # One blank line inside a table cell is normal; it only closes a
            # statement that has already reached the end of a sentence.
            blanks += 1
            if current is None or blanks > 1 or \
                    current[1].rstrip().endswith((".", ";", "!", "?")):
                current = None
                orphan = ""
            continue
        blanks = 0

        m = _PO_KEY.search(line)
        is_def = False
        if m:
            prefix = line[:m.start()]
            if not prefix.strip():
                is_def = True
            elif ":" in m.group(2) and _PO_LABEL_PREFIX.match(prefix):
                is_def = True
            if is_def and _PO_KEY_ROW.match(line[m.start():]):
                is_def = False        # mapping-grid header row, not a definition
                current = None

        if is_def:
            rest = line[m.end():].strip().strip("|").strip()
            # The statement may have opened on the line above its own key,
            # either entirely ("PSO1:" alone) or with the tail beside the key
            # ("PSO6:   qualify for employment, ..."), which a lower-case
            # opening gives away.
            if orphan and (not rest or re.match(r"^[a-z]", rest)):
                rest = (orphan + " " + rest).strip()
            entries.append([re.sub(r"\s+", "", m.group(1)).upper(),
                            rest, 0, len(rest)])
            current = entries[-1]
            orphan = ""
            continue

        if current is None:
            orphan = _po_orphan(line)   # the next key may claim it
            continue

        stmt = current[1]
        if current[2] >= _PO_MAX_CONT_LINES or len(stmt) >= _PO_MAX_CHARS:
            current = None
            continue
        line = _po_strip_gutter(raw_line, line)
        # A wrapped line either continues an unfinished sentence or opens in
        # lower case. Anything else is the next heading, so the statement ends.
        opens_lower  = bool(re.match(r"^[a-z0-9(\[]", line))
        mid_sentence = not stmt.rstrip().endswith((".", ";", "!", "?"))
        if stmt and not (opens_lower or mid_sentence):
            current = None
            orphan = _po_orphan(line)  # this line may open the next statement
            continue
        current[1] = stmt + line if stmt.endswith("-") else (stmt + " " + line).strip()
        current[2] += 1

    pos  = []
    seen = set()
    for key, stmt, _count, first_len in entries:
        if key in seen:
            continue
        stmt = re.sub(r"\s{2,}", " ", stmt).strip()
        # Split name / description on the first ':' or spaced dash. A bare
        # hyphen without surrounding spaces is kept (e.g. "Life-long Learning").
        parts = re.split(r"\s*:\s*|\s+[–\-]\s+", stmt, maxsplit=1)
        name  = parts[0].strip()
        desc  = parts[1].strip() if len(parts) > 1 else ""
        if len(parts) == 1 and 0 < first_len <= 60 and len(stmt) > first_len:
            # "PO1: Advanced Commerce Knowledge" with the body underneath:
            # the key line is the title, everything folded in is the body.
            head = stmt[:first_len].strip()
            if not head.endswith((".", ";", "!", "?")):
                name, desc = head, stmt[first_len:].strip()
        if not name and desc:
            name, desc = desc, ""
        if not name:
            continue
        seen.add(key)
        pos.append({"key": key, "name": name[:300], "desc": desc})
    return pos


# ── Multi-college PO frameworks ───────────────────────────────────────────────
# Each entry: (key, name, description_with_scoring_guide)

POS_BY_TYPE = {

    "engineering": POS,  # standard (above)

    "medical": [
        ("PO1",  "Clinician",
         "Diagnose and manage common and important health problems using sound clinical reasoning and evidence-based medicine. "
         "1=Identifies symptoms; 2=Diagnoses and prescribes; 3=Manages complex cases independently."),
        ("PO2",  "Communicator",
         "Communicate effectively with patients, families, and the healthcare team — oral, written, and empathetic communication. "
         "1=Basic communication; 2=Clear patient counselling; 3=Handles sensitive/complex communication."),
        ("PO3",  "Life-long Learner",
         "Engage in self-directed learning, critical appraisal of literature, and reflective practice throughout one's career. "
         "1=Identifies learning needs; 2=Pursues evidence independently; 3=Mentors others and drives improvement."),
        ("PO4",  "Researcher",
         "Apply research methodology, critically evaluate medical literature, and contribute to evidence-based clinical practice. "
         "1=Reads and understands research; 2=Applies evidence to practice; 3=Designs and conducts studies."),
        ("PO5",  "Professional & Ethical Practitioner",
         "Uphold professional ethics, patient rights, confidentiality, and responsibilities under NMC regulations. "
         "1=Aware of codes; 2=Applies ethical reasoning in routine cases; 3=Advocates and resolves ethical dilemmas."),
        ("PO6",  "Health System Leader",
         "Understand health systems, health policy, team-based care, and contribute to improving healthcare delivery. "
         "1=Aware of system roles; 2=Participates in team leadership; 3=Initiates quality improvement."),
        ("PO7",  "Community Health Advocate",
         "Apply principles of preventive medicine, public health, and social determinants to improve community health. "
         "1=Understands preventive care; 2=Delivers community interventions; 3=Designs public health programs."),
        ("PO8",  "Clinical & Procedural Skills",
         "Perform core clinical examinations, procedures, and emergency interventions safely and competently. "
         "1=Observes and assists; 2=Performs under supervision; 3=Performs independently and teaches others."),
        ("PO9",  "Critical Thinking",
         "Apply evidence-based reasoning to clinical decisions, interpret investigations, and manage uncertainty. "
         "1=Uses protocols; 2=Applies EBM to routine decisions; 3=Synthesises evidence for complex situations."),
        ("PO10", "Collaboration & Team Work",
         "Function effectively in inter-professional healthcare teams, respecting roles and fostering shared goals. "
         "1=Participates; 2=Contributes and coordinates; 3=Leads multidisciplinary teams."),
        ("PO11", "Patient Safety & Quality",
         "Identify and mitigate clinical risks, report adverse events, and champion a culture of safety. "
         "1=Aware of safety protocols; 2=Applies safety checklists; 3=Leads safety initiatives."),
        ("PO12", "Social Accountability",
         "Practice medicine with awareness of social equity, cultural diversity, and responsibility to under-served populations. "
         "1=Aware of disparities; 2=Adapts care to diverse patients; 3=Advocates for health equity."),
    ],

    "dental": [
        ("PO1",  "Clinical Competence",
         "Diagnose, treatment-plan, and execute dental procedures across preventive, restorative, surgical, and prosthodontic domains. "
         "1=Observes and assists; 2=Performs under supervision; 3=Independent and complex case management."),
        ("PO2",  "Oral Health Promotion",
         "Educate patients and communities on oral hygiene, dietary habits, and preventive dentistry. "
         "1=Provides basic OHI; 2=Tailors preventive plans; 3=Designs community oral health programs."),
        ("PO3",  "Communication & Patient Management",
         "Communicate clearly with patients, manage dental anxiety, and obtain informed consent. "
         "1=Basic communication; 2=Counsels on treatment options; 3=Handles complex/anxious patients."),
        ("PO4",  "Evidence-Based Practice & Research",
         "Critically appraise dental literature and apply research findings to improve clinical outcomes. "
         "1=Reads studies; 2=Applies evidence to practice; 3=Conducts and publishes research."),
        ("PO5",  "Professional Ethics & Law",
         "Uphold DCI regulations, patient confidentiality, informed consent, and ethical professional conduct. "
         "1=Knows regulations; 2=Applies ethics in standard cases; 3=Resolves complex ethical issues."),
        ("PO6",  "Public & Community Dentistry",
         "Apply epidemiology, oral health policy, and screening programs to improve population-level oral health. "
         "1=Understands public dental health; 2=Participates in camps/screening; 3=Leads community programs."),
        ("PO7",  "Critical Thinking & Clinical Reasoning",
         "Formulate differential diagnoses, investigate, and make evidence-informed clinical decisions. "
         "1=Follows protocols; 2=Analyses cases; 3=Handles diagnostically complex cases."),
        ("PO8",  "Dental Technology & Innovation",
         "Use modern dental materials, digital dentistry tools (CAD/CAM, CBCT), and emerging technologies. "
         "1=Uses standard materials; 2=Applies digital workflows; 3=Evaluates and adopts innovations."),
        ("PO9",  "Practice Management & Leadership",
         "Manage dental practice operations, staff, compliance, and quality assurance. "
         "1=Aware of management concepts; 2=Manages routine operations; 3=Leads and grows practice."),
        ("PO10", "Team Work & Collaboration",
         "Work effectively in dental teams including dental hygienists, technicians, and specialists. "
         "1=Participates; 2=Coordinates within team; 3=Leads inter-professional dental team."),
        ("PO11", "Life-long Learning",
         "Engage in CPD, self-assessment, and staying current with advances in dental science and technology. "
         "1=Attends CME; 2=Self-directs learning; 3=Contributes to dental education."),
        ("PO12", "Patient Safety & Infection Control",
         "Follow sterilisation protocols, cross-infection prevention, and patient safety standards. "
         "1=Knows protocols; 2=Implements consistently; 3=Audits and improves safety systems."),
    ],

    "law": [
        ("PO1",  "Legal Knowledge",
         "Demonstrate comprehensive knowledge of substantive and procedural law across core subjects. "
         "1=Recalls rules and statutes; 2=Applies law to facts; 3=Analyses unsettled law and policy rationale."),
        ("PO2",  "Legal Reasoning & Analysis",
         "Identify legal issues, construct logical arguments, apply precedent, and reach reasoned conclusions. "
         "1=Spot issues; 2=Analyse and argue both sides; 3=Critically synthesise complex multi-issue problems."),
        ("PO3",  "Legal Research",
         "Conduct primary and secondary legal research using databases, law reports, and academic sources. "
         "1=Locates basic statutes; 2=Finds and summarises case law; 3=Independently researches novel legal issues."),
        ("PO4",  "Legal Drafting & Writing",
         "Draft precise, clear, and legally sound documents — pleadings, contracts, opinions, and briefs. "
         "1=Drafts with guidance; 2=Prepares standard documents; 3=Drafts complex transactional or litigious documents."),
        ("PO5",  "Advocacy & Communication",
         "Deliver persuasive oral arguments, cross-examine witnesses, and present legal submissions effectively. "
         "1=Basic presentation; 2=Constructs arguments; 3=Skilled court advocacy and negotiation."),
        ("PO6",  "Client Counselling & ADR",
         "Advise clients, manage expectations, and use mediation, arbitration, or negotiation to resolve disputes. "
         "1=Interviews and listens; 2=Advises on legal options; 3=Leads ADR processes."),
        ("PO7",  "Professional Ethics & Responsibility",
         "Uphold BCI rules, duties to court, client confidentiality, and the rule of law. "
         "1=Knows Bar rules; 2=Applies ethics in standard situations; 3=Navigates complex ethical conflicts."),
        ("PO8",  "Social Justice & Access to Justice",
         "Promote access to legal services, pro-bono work, and understand law's role in social equity. "
         "1=Aware of access issues; 2=Participates in legal aid; 3=Advocates for systemic reform."),
        ("PO9",  "Transactional & Business Law Skills",
         "Structure transactions, negotiate contracts, advise on corporate, commercial, and financial law. "
         "1=Understands basic commercial concepts; 2=Advises on standard transactions; 3=Leads complex M&A/transactions."),
        ("PO10", "Leadership & Management",
         "Manage legal practice or team, mentor junior lawyers, and contribute to law firm or organisational leadership. "
         "1=Aware of management roles; 2=Coordinates within team; 3=Leads practice/organisation."),
        ("PO11", "Technology & Legal Innovation",
         "Use legal technology tools (LegalTech, e-discovery, AI), and adapt to digital legal practice. "
         "1=Uses basic tools; 2=Applies legal tech in practice; 3=Evaluates and adopts emerging technologies."),
        ("PO12", "Life-long Learning",
         "Commit to CPD, stay updated on legislative changes, and contribute to legal scholarship. "
         "1=Attends CLEs; 2=Self-directed learning; 3=Publishes or contributes to legal knowledge."),
    ],

    "pharmacy": [
        ("PO1",  "Pharmaceutical Sciences Knowledge",
         "Apply knowledge of pharmaceutical sciences including pharmaceutics, pharmacology, and medicinal chemistry. "
         "1=Recalls concepts; 2=Applies to formulation/dispensing; 3=Solves complex pharmaceutical problems."),
        ("PO2",  "Pharmaceutical Care & Patient Counselling",
         "Provide patient-centred pharmaceutical care including drug therapy review, counselling, and adherence support. "
         "1=Basic dispensing; 2=Counsels on drug use; 3=Manages complex pharmacotherapy cases."),
        ("PO3",  "Drug Information & Clinical Pharmacology",
         "Evaluate and communicate accurate drug information to patients and healthcare professionals. "
         "1=Uses references; 2=Interprets and applies drug data; 3=Provides expert drug information."),
        ("PO4",  "Pharmaceutical R&D & Formulation",
         "Apply principles of drug formulation, drug delivery systems, and pharmaceutical product development. "
         "1=Understands formulation basics; 2=Develops standard formulations; 3=Designs novel drug delivery."),
        ("PO5",  "Quality Assurance & Regulatory Affairs",
         "Apply GMP, GLP, ICH guidelines, and regulatory requirements to ensure drug safety and quality. "
         "1=Knows quality standards; 2=Implements QA protocols; 3=Leads regulatory submissions."),
        ("PO6",  "Communication & Interprofessional Collaboration",
         "Communicate effectively with patients, prescribers, and healthcare teams in oral and written form. "
         "1=Basic communication; 2=Collaborates in care team; 3=Leads inter-professional medication management."),
        ("PO7",  "Professional Ethics & Law",
         "Uphold Pharmacy Act, PCI regulations, drug laws, and professional ethical conduct. "
         "1=Knows regulations; 2=Applies ethics in dispensing; 3=Navigates complex ethical issues."),
        ("PO8",  "Public Health & Community Pharmacy",
         "Contribute to public health through immunisation, health screening, disease prevention, and health education. "
         "1=Aware of public health role; 2=Participates in health promotion; 3=Designs community pharmacy programs."),
        ("PO9",  "Critical Thinking & Evidence-Based Practice",
         "Evaluate clinical evidence and apply pharmacoeconomics to support rational drug use decisions. "
         "1=Uses standard references; 2=Critically evaluates evidence; 3=Develops EBP recommendations."),
        ("PO10", "Pharmacy Entrepreneurship & Management",
         "Manage pharmacy operations, understand pharmacoeconomics, and develop entrepreneurial mindset. "
         "1=Aware of business concepts; 2=Manages routine operations; 3=Develops and leads pharmacy business."),
        ("PO11", "Pharmaceutical Technology & Automation",
         "Use modern pharmaceutical manufacturing equipment, automation, and digital pharmacy tools. "
         "1=Operates standard equipment; 2=Applies technology in practice; 3=Evaluates and implements innovations."),
        ("PO12", "Life-long Learning",
         "Commit to CPD, stay updated on pharmacotherapy advances, and contribute to pharmacy practice. "
         "1=Attends CME; 2=Self-directed learning; 3=Mentors others and contributes to scholarship."),
    ],

    "management": [
        ("PO1",  "Business & Management Knowledge",
         "Apply core management concepts — strategy, marketing, finance, HR, operations — to business decisions. "
         "1=Recalls frameworks; 2=Applies to cases; 3=Synthesises across domains for complex decisions."),
        ("PO2",  "Critical Thinking & Problem Solving",
         "Analyse business problems, evaluate alternatives, and make evidence-informed strategic decisions. "
         "1=Identifies problems; 2=Analyses and recommends; 3=Designs innovative solutions under uncertainty."),
        ("PO3",  "Communication & Presentation",
         "Communicate business ideas effectively through reports, presentations, and digital media. "
         "1=Basic presentation; 2=Clear business communication; 3=Persuasive executive-level communication."),
        ("PO4",  "Leadership & Organisational Behaviour",
         "Lead teams, manage change, and demonstrate interpersonal and motivational leadership skills. "
         "1=Understands leadership theory; 2=Applies in team roles; 3=Leads change and inspires performance."),
        ("PO5",  "Business Ethics & CSR",
         "Apply ethical frameworks to business decisions, uphold corporate governance, and drive CSR initiatives. "
         "1=Aware of ethics codes; 2=Applies in business scenarios; 3=Champions ethical leadership."),
        ("PO6",  "Entrepreneurship & Innovation",
         "Identify opportunities, develop business models, manage risk, and launch new ventures or products. "
         "1=Understands entrepreneurship; 2=Develops business plan; 3=Launches and scales a venture."),
        ("PO7",  "Global Business Perspective",
         "Analyse international business environments, cross-cultural management, and global trade dynamics. "
         "1=Aware of globalisation; 2=Analyses international markets; 3=Develops global business strategy."),
        ("PO8",  "Quantitative & Financial Analysis",
         "Apply statistical analysis, financial modelling, and data interpretation to business decisions. "
         "1=Performs basic calculations; 2=Builds models; 3=Derives strategic insights from data."),
        ("PO9",  "Digital Business & Technology",
         "Leverage digital platforms, data analytics, and emerging technologies for business advantage. "
         "1=Uses standard tools; 2=Applies analytics; 3=Designs digital business transformation."),
        ("PO10", "Team Work & Collaboration",
         "Work effectively in diverse and cross-functional teams, respecting differences and driving shared outcomes. "
         "1=Participates; 2=Contributes and coordinates; 3=Leads diverse teams to outcomes."),
        ("PO11", "Research & Applied Learning",
         "Design and conduct business research, apply methodologies, and translate findings to practice. "
         "1=Reads and summarises; 2=Conducts guided research; 3=Designs and publishes independent research."),
        ("PO12", "Life-long Learning & Adaptability",
         "Adapt to changing business environments, pursue continuous learning, and develop professionally. "
         "1=Attends workshops; 2=Self-directed upskilling; 3=Leads learning culture in organisation."),
    ],

    "commerce": [
        ("PO1",  "Commerce & Business Knowledge",
         "Apply core concepts of commerce, trade, business organisation, and economic environment to business situations. "
         "1=Recalls concepts; 2=Applies to business cases; 3=Integrates across functions for complex decisions."),
        ("PO2",  "Accounting & Financial Reporting",
         "Prepare, analyse, and interpret financial statements in accordance with applicable accounting standards. "
         "1=Records transactions; 2=Prepares final accounts; 3=Analyses and reports on complex entities."),
        ("PO3",  "Taxation & Regulatory Compliance",
         "Compute tax liability and apply direct and indirect tax provisions, GST, and statutory filing requirements. "
         "1=Knows provisions; 2=Computes liability for standard cases; 3=Advises on planning and complex compliance."),
        ("PO4",  "Business Analysis & Problem Solving",
         "Identify business problems, evaluate alternatives, and recommend evidence-based solutions. "
         "1=Identifies issues; 2=Analyses and recommends; 3=Designs solutions under uncertainty."),
        ("PO5",  "Quantitative & Statistical Skills",
         "Apply business mathematics, statistics, and cost techniques to interpret data and support decisions. "
         "1=Performs basic computation; 2=Applies techniques to data sets; 3=Draws strategic inferences from analysis."),
        ("PO6",  "Business Communication",
         "Communicate commercial information effectively through correspondence, reports, and presentations. "
         "1=Basic correspondence; 2=Clear business reports; 3=Persuasive professional communication."),
        ("PO7",  "Business Law & Ethics",
         "Apply provisions of business, company, and contract law and uphold ethical and governance standards. "
         "1=Aware of statutes; 2=Applies law to given facts; 3=Advises on disputes and ethical dilemmas."),
        ("PO8",  "Digital & Computerised Accounting",
         "Use accounting software, spreadsheets, and digital platforms for recording, analysis, and reporting. "
         "1=Operates standard tools; 2=Maintains computerised books; 3=Automates and audits digital processes."),
        ("PO9",  "Entrepreneurship & Enterprise Skills",
         "Evaluate business opportunities, prepare project reports, and understand sources of enterprise finance. "
         "1=Understands enterprise basics; 2=Prepares a project report; 3=Plans and appraises a viable venture."),
        ("PO10", "Teamwork & Professional Conduct",
         "Work responsibly in teams and organisations, demonstrating professional discipline and accountability. "
         "1=Participates; 2=Contributes and coordinates; 3=Leads teams to defined outcomes."),
        ("PO11", "Research & Project Skills",
         "Conduct a guided business enquiry, collect and interpret data, and present findings in a structured report. "
         "1=Reviews sources; 2=Conducts guided study; 3=Designs and completes independent project work."),
        ("PO12", "Life-long Learning & Employability",
         "Pursue continuous learning, professional certification, and adapt to evolving commercial practice. "
         "1=Attends programmes; 2=Self-directed upskilling; 3=Builds sustained professional development."),
    ],

    "bba": [
        ("PO1",  "Management Foundations",
         "Apply principles of management, organisational behaviour, and business environment to organisational contexts. "
         "1=Recalls principles; 2=Applies to cases; 3=Synthesises across contexts for complex decisions."),
        ("PO2",  "Functional Area Knowledge",
         "Apply knowledge of marketing, finance, human resources, and operations to functional business problems. "
         "1=Knows functional concepts; 2=Applies within a function; 3=Integrates across functions."),
        ("PO3",  "Business Problem Solving & Decision Making",
         "Analyse business situations, evaluate alternatives, and arrive at justified managerial decisions. "
         "1=Identifies problems; 2=Analyses and recommends; 3=Decides under conflicting constraints."),
        ("PO4",  "Quantitative & Analytical Skills",
         "Apply statistics, business mathematics, and data interpretation to support managerial decisions. "
         "1=Performs computation; 2=Analyses data sets; 3=Derives strategic insight from analysis."),
        ("PO5",  "Business Communication & Presentation",
         "Communicate business ideas clearly in written, oral, and digital form to varied audiences. "
         "1=Basic communication; 2=Structured reports and presentations; 3=Persuasive stakeholder communication."),
        ("PO6",  "Leadership & Team Behaviour",
         "Work and lead in teams, manage interpersonal relations, and motivate others towards shared goals. "
         "1=Understands team roles; 2=Contributes and coordinates; 3=Leads diverse teams effectively."),
        ("PO7",  "Business Ethics & Governance",
         "Apply ethical reasoning, corporate governance norms, and social responsibility to business conduct. "
         "1=Aware of codes; 2=Applies in business scenarios; 3=Resolves ethical dilemmas and advocates standards."),
        ("PO8",  "Entrepreneurship & Innovation",
         "Identify opportunities, develop business models, and plan new ventures or product initiatives. "
         "1=Understands entrepreneurship; 2=Develops a business plan; 3=Appraises and launches a venture."),
        ("PO9",  "Digital Business & Information Systems",
         "Use digital tools, information systems, and analytics platforms for business operations and insight. "
         "1=Uses standard tools; 2=Applies systems to processes; 3=Designs digital process improvement."),
        ("PO10", "Economic & Legal Environment",
         "Analyse the economic, legal, and regulatory environment within which business organisations operate. "
         "1=Aware of environment; 2=Analyses policy impact; 3=Anticipates and plans for regulatory change."),
        ("PO11", "Research & Field Study Skills",
         "Conduct business research and field studies, apply methodology, and present actionable findings. "
         "1=Reviews literature; 2=Conducts guided research; 3=Designs and completes independent study."),
        ("PO12", "Life-long Learning & Career Readiness",
         "Adapt to changing business contexts, pursue continuous learning, and build professional competence. "
         "1=Attends workshops; 2=Self-directed upskilling; 3=Sustains long-term professional growth."),
    ],

    "bca": [
        ("PO1",  "Computing Knowledge",
         "Apply knowledge of computing fundamentals, mathematics, and programming concepts to computational problems. "
         "1=Recalls concepts; 2=Applies to standard problems; 3=Applies to complex, unfamiliar problems."),
        ("PO2",  "Problem Analysis & Algorithmic Thinking",
         "Analyse a computational problem, design an algorithm, and reason about its correctness and efficiency. "
         "1=Traces given algorithms; 2=Designs algorithms for stated problems; 3=Evaluates and optimises complexity."),
        ("PO3",  "Software Design & Development",
         "Design, implement, test, and document software solutions using appropriate programming paradigms. "
         "1=Writes small programs; 2=Builds modular applications; 3=Designs and tests complete systems."),
        ("PO4",  "Database & Information Management",
         "Design and query relational databases and manage data integrity, security, and transactions. "
         "1=Writes basic queries; 2=Designs normalised schemas; 3=Optimises and administers databases."),
        ("PO5",  "Web & Application Development",
         "Develop web and mobile applications using current frameworks, standards, and user interface practices. "
         "1=Builds static pages; 2=Develops dynamic applications; 3=Delivers deployed, responsive applications."),
        ("PO6",  "Networking & Operating Systems",
         "Apply concepts of computer networks, operating systems, and system administration to computing environments. "
         "1=Understands concepts; 2=Configures standard setups; 3=Diagnoses and secures complex environments."),
        ("PO7",  "Modern Tool & Platform Usage",
         "Select and use contemporary development tools, environments, and cloud platforms productively. "
         "1=Uses prescribed tools; 2=Selects suitable tools; 3=Integrates toolchains for delivery."),
        ("PO8",  "Project Management & Teamwork",
         "Plan, execute, and deliver computing projects collaboratively, managing scope, time, and documentation. "
         "1=Completes assigned tasks; 2=Coordinates a team module; 3=Leads project delivery end to end."),
        ("PO9",  "Professional Ethics & Cyber Law",
         "Apply professional ethics, data privacy norms, intellectual property, and cyber law to computing practice. "
         "1=Aware of norms; 2=Applies in practice; 3=Advises on compliance and ethical dilemmas."),
        ("PO10", "Communication & Documentation",
         "Communicate technical content effectively through documentation, reports, and presentations. "
         "1=Basic documentation; 2=Clear technical reports; 3=Presents to technical and non-technical audiences."),
        ("PO11", "Research, Innovation & Emerging Technologies",
         "Investigate emerging technologies and apply enquiry to develop innovative computing solutions. "
         "1=Reads and summarises; 2=Prototypes with new technology; 3=Designs and evaluates novel solutions."),
        ("PO12", "Life-long Learning & Professional Development",
         "Engage in continuous self-learning to keep pace with rapid change in computing and allied fields. "
         "1=Follows guided learning; 2=Self-directed upskilling; 3=Sustains independent professional growth."),
    ],

    "architecture": [
        ("PO1",  "Design Thinking & Creativity",
         "Generate, develop, and communicate innovative architectural design concepts for diverse programmes and contexts. "
         "1=Follows briefs; 2=Develops original concepts; 3=Creates culturally and functionally complex designs."),
        ("PO2",  "Building Technology & Construction",
         "Apply knowledge of structural systems, building materials, and construction technology to design. "
         "1=Identifies materials/systems; 2=Integrates technology into design; 3=Innovates with construction methods."),
        ("PO3",  "Environmental Sustainability & Climate",
         "Design for passive climate control, energy efficiency, green buildings, and sustainable urban development. "
         "1=Aware of sustainability; 2=Applies green design; 3=Leads net-zero or bioclimatic projects."),
        ("PO4",  "Architectural History & Theory",
         "Analyse the historical, philosophical, and cultural context of architecture and apply critical theory to design. "
         "1=Identifies styles/periods; 2=Analyses precedents; 3=Develops theory-informed design arguments."),
        ("PO5",  "Structural Systems",
         "Select and integrate appropriate structural systems in architectural design with awareness of loads and safety. "
         "1=Identifies structural types; 2=Integrates structure in design; 3=Innovates with structural expression."),
        ("PO6",  "Building Services & MEP",
         "Integrate mechanical, electrical, plumbing, and fire safety systems into building design. "
         "1=Aware of services; 2=Coordinates services in design; 3=Leads integrated building performance design."),
        ("PO7",  "Urban Design & Planning",
         "Understand urban morphology, land use, master planning, and contribute to equitable urban environments. "
         "1=Reads urban context; 2=Designs at urban scale; 3=Leads urban regeneration projects."),
        ("PO8",  "Professional Practice & Ethics",
         "Uphold COA regulations, manage project delivery, contracts, client relations, and professional ethics. "
         "1=Knows regulations; 2=Manages standard projects; 3=Leads complex multi-stakeholder projects."),
        ("PO9",  "Representation & Communication",
         "Produce architectural drawings, models, renders, and presentations that communicate design intent. "
         "1=Manual and CAD drawing; 2=Advanced visualisation; 3=Compelling multi-media presentations."),
        ("PO10", "Research & Critical Inquiry",
         "Conduct architectural research, evaluate built work, and contribute to design knowledge. "
         "1=Reads architectural literature; 2=Conducts guided research; 3=Publishes original research."),
        ("PO11", "Inclusive & Accessible Design",
         "Design spaces that are universally accessible, socially inclusive, and responsive to diverse user needs. "
         "1=Aware of accessibility standards; 2=Applies inclusive design principles; 3=Champions universal design."),
        ("PO12", "Life-long Learning & Professional Development",
         "Engage in CPD, develop expertise in specialist areas, and contribute to architectural profession. "
         "1=Attends seminars; 2=Self-directed specialisation; 3=Mentors and contributes to discourse."),
    ],

    "agriculture": [
        ("PO1",  "Crop Production & Agronomy",
         "Apply principles of crop science, agronomy, and soil science for sustainable food and fibre production. "
         "1=Identifies crops and practices; 2=Plans crop production; 3=Optimises for productivity and sustainability."),
        ("PO2",  "Soil, Water & Resource Management",
         "Manage soil fertility, water resources, and land use for productive and sustainable agriculture. "
         "1=Understands soil-water relations; 2=Implements conservation practices; 3=Designs watershed programs."),
        ("PO3",  "Plant Protection & Pest Management",
         "Diagnose and manage crop diseases, pests, and weeds using IPM and biocontrol strategies. "
         "1=Identifies pests and diseases; 2=Applies control measures; 3=Designs IPM programs."),
        ("PO4",  "Agricultural Engineering & Mechanisation",
         "Apply farm machinery, irrigation technology, and post-harvest equipment to improve farm efficiency. "
         "1=Operates machinery; 2=Selects and applies equipment; 3=Designs and evaluates mechanisation systems."),
        ("PO5",  "Agricultural Economics & Farm Management",
         "Apply economic principles, marketing, and financial management to farming and agribusiness. "
         "1=Understands farm accounts; 2=Prepares farm plans; 3=Leads agribusiness ventures."),
        ("PO6",  "Research Methods & Data Analysis",
         "Design field experiments, analyse agricultural data, and interpret results for recommendation. "
         "1=Assists in experiments; 2=Designs and conducts trials; 3=Publishes research findings."),
        ("PO7",  "Sustainability & Environmental Stewardship",
         "Adopt sustainable agricultural practices that conserve biodiversity, reduce emissions, and improve ecosystem services. "
         "1=Aware of sustainability; 2=Applies sustainable practices; 3=Designs climate-resilient systems."),
        ("PO8",  "Extension & Rural Communication",
         "Transfer technology to farmers through extension services, demonstrations, and rural communication. "
         "1=Communicates with farmers; 2=Organises demonstrations; 3=Leads extension programs."),
        ("PO9",  "Post-Harvest Technology & Food Safety",
         "Apply principles of post-harvest management, food processing, and quality assurance in agri-food chains. "
         "1=Knows post-harvest basics; 2=Applies processing techniques; 3=Designs food safety systems."),
        ("PO10", "Entrepreneurship & Agribusiness",
         "Develop entrepreneurial skills to create value-added products, agri-startups, and rural enterprises. "
         "1=Aware of agribusiness; 2=Develops business plan; 3=Launches and scales rural enterprise."),
        ("PO11", "Digital Agriculture & Precision Farming",
         "Use drones, IoT, remote sensing, and data analytics for precision agriculture and smart farming. "
         "1=Uses basic digital tools; 2=Applies precision farming; 3=Designs smart agriculture systems."),
        ("PO12", "Professional Ethics & Governance",
         "Practice agriculture with integrity, follow ICAR regulations, and contribute to agricultural policy. "
         "1=Knows regulatory framework; 2=Applies ethical practices; 3=Advocates for science-based policy."),
    ],

    "science": [
        ("PO1",  "Scientific Knowledge",
         "Apply core concepts, principles, and theories of the discipline to explain natural phenomena and solve problems. "
         "1=Recalls concepts; 2=Applies principles; 3=Integrates concepts to solve complex problems."),
        ("PO2",  "Scientific Inquiry & Problem Solving",
         "Formulate questions, frame hypotheses, and apply the scientific method to investigate problems systematically. "
         "1=Identifies problems; 2=Designs an approach; 3=Conducts independent inquiry and draws conclusions."),
        ("PO3",  "Experimentation & Laboratory Skills",
         "Perform experiments safely and accurately, record observations, and handle instruments and laboratory protocols. "
         "1=Follows procedures; 2=Conducts experiments accurately; 3=Designs and troubleshoots experiments."),
        ("PO4",  "Analytical & Quantitative Reasoning",
         "Apply mathematical, statistical, and logical reasoning to interpret data and validate scientific results. "
         "1=Performs basic calculations; 2=Analyses data sets; 3=Models and interprets complex data."),
        ("PO5",  "Modern Tools & ICT Usage",
         "Use scientific software, instrumentation, and digital tools for computation, simulation, and data analysis. "
         "1=Uses standard tools; 2=Applies tools to problems; 3=Selects and adapts advanced tools."),
        ("PO6",  "Critical Thinking & Scientific Temper",
         "Evaluate evidence objectively, question assumptions, and distinguish science from pseudoscience. "
         "1=Aware of evidence-based reasoning; 2=Analyses claims critically; 3=Synthesises balanced judgements."),
        ("PO7",  "Environment & Sustainability",
         "Understand the impact of science on the environment and society and promote sustainable practices. "
         "1=Understands impact; 2=Analyses environmental issues; 3=Designs sustainable solutions."),
        ("PO8",  "Ethics & Scientific Integrity",
         "Uphold research ethics, academic honesty, data integrity, and responsible conduct of science. "
         "1=Aware of ethical norms; 2=Applies integrity in work; 3=Champions ethical scientific practice."),
        ("PO9",  "Individual & Team Work",
         "Work effectively as an individual and as a member or leader in diverse and collaborative teams. "
         "1=Participates in team activities; 2=Contributes and collaborates; 3=Leads and manages teams."),
        ("PO10", "Communication",
         "Communicate scientific ideas clearly through reports, presentations, and visual representation of data. "
         "1=Aware of communication needs; 2=Communicates adequately; 3=Communicates proficiently in multiple modes."),
        ("PO11", "Research Aptitude & Innovation",
         "Conduct guided research, review literature, and apply findings to generate new ideas or applications. "
         "1=Reads and summarises; 2=Conducts guided research; 3=Designs independent research."),
        ("PO12", "Life-long Learning",
         "Recognise the need for, and engage in, independent and life-long learning to keep pace with advances. "
         "1=Aware of need; 2=Pursues self-directed learning; 3=Demonstrates reflective, continuous learning."),
    ],

    "arts": [
        ("PO1",  "Disciplinary Knowledge",
         "Demonstrate comprehensive understanding of the concepts, theories, and texts of the chosen discipline. "
         "1=Recalls key ideas; 2=Applies concepts to contexts; 3=Synthesises across themes and perspectives."),
        ("PO2",  "Critical Thinking & Analytical Reasoning",
         "Analyse ideas, arguments, and texts critically and construct well-reasoned, evidence-based conclusions. "
         "1=Identifies arguments; 2=Analyses and evaluates; 3=Synthesises complex, multi-perspective arguments."),
        ("PO3",  "Communication Skills",
         "Express ideas clearly and persuasively in written and spoken forms for diverse audiences. "
         "1=Basic expression; 2=Clear and structured communication; 3=Persuasive and audience-aware communication."),
        ("PO4",  "Research-Related Skills",
         "Frame research questions, gather and evaluate sources, and present findings with proper referencing. "
         "1=Locates basic sources; 2=Conducts guided research; 3=Designs and presents independent research."),
        ("PO5",  "Information & Digital Literacy",
         "Locate, evaluate, and use information and digital tools responsibly for study and inquiry. "
         "1=Uses basic resources; 2=Evaluates sources critically; 3=Applies digital tools for scholarship."),
        ("PO6",  "Social & Cultural Awareness",
         "Appreciate cultural diversity, historical context, and multiple social perspectives. "
         "1=Aware of diversity; 2=Analyses social/cultural contexts; 3=Engages critically with plural perspectives."),
        ("PO7",  "Environment & Sustainability",
         "Understand human–environment relationships and the social dimensions of sustainable development. "
         "1=Understands issues; 2=Analyses social-environmental links; 3=Advocates for sustainable practices."),
        ("PO8",  "Ethics, Values & Moral Reasoning",
         "Apply ethical reasoning, recognise values, and act with academic and personal integrity. "
         "1=Aware of values; 2=Applies ethical reasoning; 3=Navigates complex ethical questions."),
        ("PO9",  "Teamwork & Collaboration",
         "Work effectively and respectfully in diverse groups toward shared goals. "
         "1=Participates; 2=Contributes and coordinates; 3=Leads diverse teams to outcomes."),
        ("PO10", "Creative & Reflective Expression",
         "Demonstrate creativity, imagination, and reflective self-awareness in academic and creative work. "
         "1=Follows models; 2=Produces original work; 3=Creates innovative, reflective work."),
        ("PO11", "Social Responsibility & Citizenship",
         "Engage with community, uphold democratic values, and contribute to social well-being as a responsible citizen. "
         "1=Aware of civic roles; 2=Participates in community; 3=Leads socially responsible initiatives."),
        ("PO12", "Life-long Learning",
         "Recognise the need for, and engage in, independent and life-long learning across changing contexts. "
         "1=Aware of need; 2=Pursues self-directed learning; 3=Demonstrates reflective, continuous learning."),
    ],
}

# Mapping college_type → display metadata
COLLEGE_TYPE_META = {
    "engineering":   {"label": "Engineering",            "accreditation": "OBE",        "short": "Engg"},
    "medical":       {"label": "Medical",                "accreditation": "NMC",        "short": "Med"},
    "dental":        {"label": "Dental",                 "accreditation": "DCI",        "short": "Dent"},
    "law":           {"label": "Law",                    "accreditation": "BCI",        "short": "Law"},
    "pharmacy":      {"label": "Pharmacy",               "accreditation": "PCI",        "short": "Pharm"},
    "management":    {"label": "Management",             "accreditation": "AICTE/AACSB","short": "Mgmt"},
    "commerce":      {"label": "Commerce (B.Com)",      "accreditation": "UGC/NAAC",   "short": "Com"},
    "bba":           {"label": "BBA / Business Admin",  "accreditation": "UGC/NAAC",   "short": "BBA"},
    "bca":           {"label": "BCA / Computer Appl.",  "accreditation": "UGC/NAAC",   "short": "BCA"},
    "architecture":  {"label": "Architecture & Planning","accreditation": "COA",        "short": "Arch"},
    "agriculture":   {"label": "Agriculture & Allied",   "accreditation": "ICAR/ICAR",  "short": "Agri"},
    "nursing":       {"label": "Nursing",                "accreditation": "INC",        "short": "Nurse"},
    "science":       {"label": "Science (Degree)",        "accreditation": "UGC/NAAC",   "short": "Sci"},
    "arts":          {"label": "Arts (Degree)",           "accreditation": "UGC/NAAC",   "short": "Arts"},
    "science_arts":  {"label": "Science & Arts (Degree)", "accreditation": "UGC/NAAC",   "short": "Sci/Arts"},
}

# ── Structured PO dataset ─────────────────────────────────────────────────────
# po_data.json is generated by build_po_data.py from the source PO documents in
# POs/. It is the source of truth for per-type and per-branch Programme Outcomes.
# The hardcoded POS_BY_TYPE above remains a fallback for any type absent from it.
_PO_DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "po_data.json")


def _load_po_data() -> dict:
    try:
        with open(_PO_DATA_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


PO_DATA = _load_po_data()


def _po_tuples(rows) -> list:
    """Convert JSON [key, name, statement] rows into (key, name, desc) tuples."""
    return [tuple(r) for r in rows]


# Branches available under the combined "Science & Arts (Degree)" type, derived
# from the dataset. Each entry: (code, label, po_stream).
SCIENCE_ARTS_BRANCHES = [
    (code, b.get("label", code), b.get("stream", "science"))
    for code, b in PO_DATA.get("science_arts", {}).get("branches", {}).items()
]
# code -> (label, po_stream) lookup
BRANCH_BY_CODE = {code: (label, stream) for code, label, stream in SCIENCE_ARTS_BRANCHES}


def get_branch_label(branch_code: str) -> str:
    """Return the human-readable label for a branch code (or '' if unknown)."""
    entry = BRANCH_BY_CODE.get(branch_code or "")
    return entry[0] if entry else ""


def get_pos_for_type(college_type: str, branch: str = None) -> list:
    """Return the PO list for a given college type (defaults to engineering).

    Prefers the structured dataset (po_data.json, parsed from each college's PO
    document). For the combined "science_arts" type the PO set comes from the
    selected branch. Falls back to the curated hardcoded POS_BY_TYPE for any
    type/branch not present in the dataset.
    """
    ct = college_type or "engineering"
    section = PO_DATA.get(ct)
    if section:
        if section.get("mode") == "branched":
            entry = section.get("branches", {}).get(branch or "")
            if entry:
                return _po_tuples(entry["pos"])
        elif section.get("pos"):
            return _po_tuples(section["pos"])
    # Fallbacks when the dataset lacks this type/branch.
    if ct == "science_arts":
        entry = BRANCH_BY_CODE.get(branch or "")
        stream = entry[1] if entry else "science"
        return POS_BY_TYPE.get(stream, POS)
    return POS_BY_TYPE.get(ct, POS)


# ── CO / course parsing ───────────────────────────────────────────────────────

def parse_cos_for_mapping(text: str) -> list[dict]:
    """Extract CO statements from text produced by generate_cos.py.

    Returns list of {"num": int, "statement": str}.
    Skips table rows (lines starting with |) to avoid grabbing CO column headers.
    """
    cos = []
    for line in text.split('\n'):
        s = line.strip()
        if s.startswith('|'):
            continue
        m = re.match(r'CO(\d+):\s*(.+)', s)
        if m:
            cos.append({"num": int(m.group(1)), "statement": m.group(2).strip()})
    return cos


def parse_course_header(text: str) -> tuple[str, str]:
    """Extract (course_code, course_title) from a CO file's header line.

    Handles two formats produced by generate_cos.py:
      TXT / raw:  ## 23CS5AEAST: Automated Software Testing  [Semester 5]
      DOCX text:  23CS5AEAST: Automated Software Testing  [Semester 5]
    Returns ("COURSE", "Untitled") if not found.
    """
    for line in text.split('\n'):
        s = line.strip().lstrip('#').strip()
        # Match CODE: Title [optional semester tag]. The lookaheads allow the
        # hyphen so a code like "DS-503" or "FMAC-MJ-701", whose digits all sit
        # behind a hyphen, is still recognised.
        m = re.match(
            r'((?=[A-Z0-9\-]*[A-Z])(?=[A-Z0-9\-]*\d)[A-Z0-9\-]{4,20})\s*:\s*(.+?)(?:\s*\[Semester\s*\d+\])?\s*$',
            s
        )
        if m:
            code  = m.group(1).strip()
            title = m.group(2).strip()
            # Skip generic section headers that look like codes (e.g. "CO1: ...")
            if re.match(r'CO\d+', code):
                continue
            return code, title
    return "COURSE", "Untitled"


# ── Prompt builder ────────────────────────────────────────────────────────────

_MAPPING_SYSTEM = """\
You are an expert OBE evaluator tasked with generating a CO-PO mapping table.

SCORING RUBRIC (strictly follow):
  3 – Major   : CO directly and thoroughly addresses this PO. The topic is fully introduced,
                developed, and reinforced throughout the course. Learner can SOLVE / DESIGN /
                EVALUATE independently.
  2 – Moderate: CO partially addresses this PO. Topic is introduced and developed with support.
                Learner can ANALYZE / APPLY with guidance.
  1 – Minor   : CO has a minor or indirect connection to this PO. Topic is mentioned for
                awareness. Learner can IDENTIFY / EXPLAIN / OBSERVE.
  0 – None    : CO has no meaningful relationship to this PO.

DECISION LOGIC (one-step):
  For each CO–PO pair ask:
    (a) Does any PO element described below appear in the CO statement?
    (b) What depth of learning does the CO require?
  The answer directly yields 0 / 1 / 2 / 3. No guessing; no padding non-zero values.

OBE EXPECTATION: A typical 5–6 CO course maps to 5–8 POs. Scores of 2 or 3 should be earned,
not given by default. Most COs will map to only 2–4 POs significantly.

OUTPUT FORMAT — return ONLY a JSON object, no explanation, no markdown fences:
{
  "mapping": [
    { "co": "CO1", "scores": { "<PO_KEY>": 0|1|2|3, ... } },
    { "co": "CO2", "scores": { ... } },
    ...
  ]
}
Use EXACTLY the PO keys listed in the user message. Include ALL COs from the input.
"""


def _build_user_message(cos: list[dict], course_code: str, course_title: str,
                        pos=None) -> str:
    _pos = pos if pos is not None else POS
    po_block = "\n".join(
        f"{key} – {name}: {desc}"
        for key, name, desc in _pos
    )
    co_block  = "\n".join(f"CO{co['num']}: {co['statement']}" for co in cos)
    key_list  = ", ".join(f'"{k}"' for k, _, _ in _pos)
    return (
        f"Course: {course_code} — {course_title}\n\n"
        f"PROGRAMME OUTCOMES (with scoring guidance):\n{po_block}\n\n"
        f"COURSE OUTCOMES TO MAP:\n{co_block}\n\n"
        f"PO keys to use in your JSON (in this order): {key_list}\n\n"
        "Generate the CO-PO mapping table as specified."
    )


# ── AI calls ──────────────────────────────────────────────────────────────────

def generate_mapping_stream(client, cos: list[dict], course_code: str, course_title: str,
                            pos=None):
    """Yield raw text chunks from the API stream."""
    _pos = pos if pos is not None else POS
    user_msg = _build_user_message(cos, course_code, course_title, _pos)
    # ~20 tokens per PO per CO, plus overhead
    max_tokens = max(1500, 300 + len(cos) * (100 + len(_pos) * 20))
    with client.messages.stream(
        model="claude-haiku-4-5-20251001",
        max_tokens=max_tokens,
        system=_MAPPING_SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    ) as stream:
        for text in stream.text_stream:
            yield text


def generate_mapping(client, cos: list[dict], course_code: str, course_title: str,
                     pos=None) -> str:
    """Non-streaming: return the full response text."""
    result = ""
    for chunk in generate_mapping_stream(client, cos, course_code, course_title, pos=pos):
        result += chunk
    return result


# ── Response parsing ──────────────────────────────────────────────────────────

def _extract_json(raw: str) -> dict | None:
    """Try several strategies to extract a JSON object from model output."""
    # Strategy 1: strip fences, parse directly
    cleaned = re.sub(r"```(?:json)?\s*|\s*```", "", raw).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Strategy 2: find the outermost { ... } span
    start = cleaned.find('{')
    end   = cleaned.rfind('}')
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError:
            pass

    return None


def parse_mapping_response(raw: str, cos: list[dict], po_keys=None) -> list[dict]:
    """Parse the AI JSON response into a list of {co, statement, scores} dicts.

    Falls back to zeros for any CO or PO that is missing from the response.
    po_keys: list of PO key strings to expect; defaults to the standard 12.
    """
    _po_keys   = po_keys if po_keys is not None else PO_KEYS
    co_map     = {co["num"]: co["statement"] for co in cos}
    zero_scores = {k: 0 for k in _po_keys}

    data = _extract_json(raw)
    rows = data.get("mapping", []) if data else []

    parsed = []
    seen = set()
    for row in rows:
        label = str(row.get("co", ""))
        m = re.match(r'CO(\d+)', label)
        if not m:
            continue
        num = int(m.group(1))
        scores_raw = row.get("scores", {})
        scores = {}
        for k in _po_keys:
            try:
                v = int(scores_raw.get(k, 0))
                scores[k] = max(0, min(3, v))
            except (ValueError, TypeError):
                scores[k] = 0
        parsed.append({
            "co":        f"CO{num}",
            "num":       num,
            "statement": co_map.get(num, ""),
            "scores":    scores,
        })
        seen.add(num)

    # Ensure every input CO appears (fill missing with zeros)
    for co in cos:
        if co["num"] not in seen:
            parsed.append({
                "co":        f"CO{co['num']}",
                "num":       co["num"],
                "statement": co["statement"],
                "scores":    dict(zero_scores),
            })

    parsed.sort(key=lambda r: r["num"])
    return parsed


# ── Summary helpers ───────────────────────────────────────────────────────────

def mapping_summary(rows: list[dict]) -> str:
    """Return a one-line summary: how many POs each mapping level covers."""
    counts = {0: 0, 1: 0, 2: 0, 3: 0}
    for row in rows:
        for v in row["scores"].values():
            counts[v] = counts.get(v, 0) + 1
    parts = []
    if counts[3]: parts.append(f"Major (3): {counts[3]}")
    if counts[2]: parts.append(f"Moderate (2): {counts[2]}")
    if counts[1]: parts.append(f"Minor (1): {counts[1]}")
    parts.append(f"None (0): {counts[0]}")
    return "CO–PO Mapping Distribution — " + " | ".join(parts)


def active_pos(rows: list[dict], all_pos=None) -> list[str]:
    """Return PO keys that have at least one non-zero score across all COs.

    When all_pos is None, derives the full key list from the rows themselves
    (preserving standard order then custom keys alphabetically).
    """
    if all_pos is None:
        seen_keys: list[str] = []
        seen_set: set[str]   = set()
        for r in rows:
            for k in r["scores"]:
                if k not in seen_set:
                    seen_set.add(k)
                    seen_keys.append(k)
        std_order = {k: i for i, k in enumerate(PO_KEYS)}
        all_pos = sorted(seen_keys, key=lambda k: (std_order.get(k, 999), k))
    if not all_pos:
        all_pos = PO_KEYS
    active = [k for k in all_pos if any(r["scores"].get(k, 0) > 0 for r in rows)]
    return active if active else all_pos


# ── Save: TXT ─────────────────────────────────────────────────────────────────

def save_txt(rows: list[dict], course_code: str, course_title: str, output_path: str,
             title: str = "CO-PO Mapping Table", pos_meta: list | None = None):
    pos = active_pos(rows)
    col = 8
    co_w = 6

    sep = "+" + "-" * (co_w + 2) + ("+" + "-" * (col + 2)) * len(pos) + "+"
    def row_line(cells):
        return "| " + cells[0].ljust(co_w) + " |" + "".join(
            " " + str(c).center(col) + " |" for c in cells[1:]
        )

    lines = [
        title.upper(),
        f"Course: {course_code} — {course_title}",
        "",
        sep,
        row_line(["CO \\ PO"] + pos),
        sep,
    ]
    for r in rows:
        cells = [r["co"]] + [r["scores"].get(k, 0) for k in pos]
        lines.append(row_line(cells))
    lines.append(sep)
    lines.append("")
    lines.append(mapping_summary(rows))
    lines.append("")
    # Describe the POs actually in use. pos_meta carries the configured list
    # (college-type framework, or the institution's own uploaded PO/PSO set);
    # the engineering POS list is only a fallback for legacy callers.
    meta = pos_meta if pos_meta else POS
    has_pso = any(str(k).upper().startswith("PSO") for k, *_ in meta)
    lines.append("PO / PSO Descriptions:" if has_pso else "PO Descriptions:")
    for key, name, *_rest in meta:
        if key in pos:
            lines.append(f"  {key}: {name}")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("\n".join(lines))


# ── Save: DOCX ────────────────────────────────────────────────────────────────

_SCORE_COLORS = {
    3: (198, 224, 180),   # green
    2: (255, 242, 204),   # yellow
    1: (221, 235, 247),   # blue-light
    0: (255, 255, 255),   # white
}


def save_docx(rows: list[dict], course_code: str, course_title: str, output_path: str, title: str = "CO–PO Mapping Table"):
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    def _set_cell_bg(cell, rgb):
        r, g, b = rgb
        hex_color = f"{r:02X}{g:02X}{b:02X}"
        tc = cell._tc
        tcPr = tc.get_or_add_tcPr()
        shd = OxmlElement('w:shd')
        shd.set(qn('w:val'), 'clear')
        shd.set(qn('w:color'), 'auto')
        shd.set(qn('w:fill'), hex_color)
        tcPr.append(shd)

    pos = active_pos(rows)
    doc = Document()
    for sec in doc.sections:
        sec.orientation = 1  # landscape
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
        sec.left_margin = sec.right_margin = Inches(0.7)
        sec.top_margin = sec.bottom_margin = Inches(0.7)

    doc.add_heading(title, 0)
    p = doc.add_paragraph(f"Course: {course_code} — {course_title}")
    p.runs[0].font.size = Pt(11)

    ncols = 1 + len(pos)
    tbl = doc.add_table(rows=1 + len(rows), cols=ncols)
    tbl.style = 'Table Grid'

    # Header row
    hdr = tbl.rows[0].cells
    hdr[0].text = "CO \\ PO"
    for i, k in enumerate(pos, 1):
        hdr[i].text = k
    for cell in hdr:
        _set_cell_bg(cell, (180, 198, 231))
        for para in cell.paragraphs:
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if para.runs:
                para.runs[0].bold = True
                para.runs[0].font.size = Pt(9)

    # Data rows
    for ri, r in enumerate(rows, 1):
        cells = tbl.rows[ri].cells
        cells[0].text = r["co"]
        cells[0].paragraphs[0].runs[0].bold = True if cells[0].paragraphs[0].runs else None
        if cells[0].paragraphs[0].runs:
            cells[0].paragraphs[0].runs[0].font.size = Pt(9)
        for ci, k in enumerate(pos, 1):
            v = r["scores"].get(k, 0)
            cells[ci].text = str(v) if v else "–"
            _set_cell_bg(cells[ci], _SCORE_COLORS[v])
            for para in cells[ci].paragraphs:
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if para.runs:
                    para.runs[0].font.size = Pt(9)
                    if v == 3:
                        para.runs[0].bold = True

    doc.add_paragraph()
    doc.add_paragraph(mapping_summary(rows)).runs[0].font.size = Pt(9) if doc.paragraphs[-1].runs else None

    legend_para = doc.add_paragraph()
    legend_para.add_run("Legend: ").bold = True
    legend_para.add_run("3 = Major  |  2 = Moderate  |  1 = Minor  |  0 / – = None")
    if legend_para.runs:
        for run in legend_para.runs:
            run.font.size = Pt(9)

    doc.save(output_path)


# ── Save: PDF ─────────────────────────────────────────────────────────────────

def save_pdf(rows: list[dict], course_code: str, course_title: str, output_path: str, title: str = "CO-PO Mapping Table"):
    from fpdf import FPDF, XPos, YPos

    def _safe(s):
        s = s.replace('—', '-').replace('–', '-').replace('’', "'")
        return s.encode('latin-1', errors='replace').decode('latin-1')

    pos = active_pos(rows)

    pdf = FPDF(orientation='L', unit='mm', format='A4')
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    pdf.set_margins(12, 12, 12)

    page_w = pdf.w - 2 * pdf.l_margin   # usable width in landscape A4 ~270 mm

    # Title
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 9, _safe(title), align="C",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 7, _safe(f"Course: {course_code} — {course_title}"), align="C",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    # Column widths
    co_w = 18
    po_w = (page_w - co_w) / len(pos)
    ROW_H = 7

    # Header
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_fill_color(180, 198, 231)
    pdf.cell(co_w, ROW_H, "CO \\ PO", border=1, fill=True, align="C")
    for k in pos:
        pdf.cell(po_w, ROW_H, k, border=1, fill=True, align="C")
    pdf.ln(ROW_H)

    # Fill colours
    _fill = {
        3: (198, 224, 180),
        2: (255, 242, 204),
        1: (221, 235, 247),
        0: (255, 255, 255),
    }

    # Data rows
    for r in rows:
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(240, 240, 240)
        pdf.cell(co_w, ROW_H, r["co"], border=1, fill=True, align="C")
        for k in pos:
            v = r["scores"].get(k, 0)
            pdf.set_fill_color(*_fill[v])
            pdf.set_font("Helvetica", "B" if v == 3 else "", 8)
            pdf.cell(po_w, ROW_H, str(v) if v else "-", border=1, fill=True, align="C")
        pdf.ln(ROW_H)

    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 8)
    pdf.cell(0, 6, _safe(mapping_summary(rows)), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(0, 6, "Legend:  3 = Major  |  2 = Moderate  |  1 = Minor  |  0 / - = None",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.output(output_path)


# ── CLI entry point ───────────────────────────────────────────────────────────

def main():
    import anthropic
    import tempfile

    if len(sys.argv) < 2:
        print("Usage: python generate_po_mapping.py <co_file.txt|co_file.pdf|co_file.docx>")
        sys.exit(1)

    path = sys.argv[1]
    if not os.path.exists(path):
        print(f"Error: File not found: {path}")
        sys.exit(1)

    ext = os.path.splitext(path)[1].lower()

    # Read CO text
    if ext == ".pdf":
        from generate_qbank import load_cos_from_pdf
        from generate_cos import extract_pdf
        cos     = load_cos_from_pdf(path)
        co_text = extract_pdf(path)   # full text for header detection
    elif ext in (".docx", ".doc"):
        from generate_cos import extract_docx
        co_text = extract_docx(path)
        cos = parse_cos_for_mapping(co_text)
    elif ext == ".txt":
        from generate_cos import extract_txt
        co_text = extract_txt(path)
        cos = parse_cos_for_mapping(co_text)
    else:
        print(f"Unsupported file type '{ext}'")
        sys.exit(1)

    if not cos:
        print("No COs found in the file.")
        sys.exit(1)

    course_code, course_title = parse_course_header(co_text)
    print(f"\nCourse : {course_code} — {course_title}")
    print(f"COs found: {len(cos)}")
    for co in cos:
        print(f"  CO{co['num']}: {co['statement'][:80]}{'...' if len(co['statement']) > 80 else ''}")

    print("\nGenerating CO-PO Mapping…")
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=60.0, max_retries=3)

    raw = ""
    for chunk in generate_mapping_stream(client, cos, course_code, course_title):
        print(chunk, end="", flush=True)
        raw += chunk
    print("\n")

    rows = parse_mapping_response(raw, cos)

    print("\n" + "=" * 60)
    print("Output format:")
    print("  1. txt")
    print("  2. docx  (Word)")
    print("  3. pdf")
    fmt_input = input("Enter 1, 2, or 3 [default: 2]: ").strip()
    fmt = {"1": "txt", "2": "docx", "3": "pdf"}.get(fmt_input, "docx")

    base = os.path.splitext(path)[0]
    output_path = f"{base}_CO_PO_Mapping.{fmt}"

    if fmt == "txt":
        save_txt(rows, course_code, course_title, output_path)
    elif fmt == "docx":
        save_docx(rows, course_code, course_title, output_path)
    elif fmt == "pdf":
        save_pdf(rows, course_code, course_title, output_path)

    print(f"\nSaved to: {output_path}")
    print(mapping_summary(rows))


if __name__ == "__main__":
    main()
