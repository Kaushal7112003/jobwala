"""Modular AI, Skill Extraction, Semantic Job Matching & Interview Engine for Jobwala."""

from __future__ import annotations

import math
import re
from collections import Counter
from io import BytesIO
from pypdf import PdfReader

SKILL_TAXONOMY = {
    "Backend & Languages": [
        "Python", "Flask", "Django", "FastAPI", "Java", "C++", "SQL", "REST API",
        "SQLAlchemy", "Node.js", "PHP",
    ],
    "Databases": [
        "MySQL", "PostgreSQL", "SQLite", "MongoDB", "Redis",
    ],
    "Frontend & UI": [
        "HTML", "HTML5", "CSS", "CSS3", "JavaScript", "Bootstrap", "React",
        "Tailwind", "Figma", "UI/UX", "Responsive Design",
    ],
    "AI, Data & Analytics": [
        "Generative AI", "RAG", "Agentic AI", "LLM", "Embeddings", "FAISS",
        "Chroma", "OpenAI", "Pandas", "NumPy", "Machine Learning", "Data Visualization",
        "Statistics", "Prompt Engineering",
    ],
    "Tools & Practices": [
        "Git", "GitHub", "Docker", "Pytest", "Testing", "Agile", "SEO",
        "SEM", "Analytics", "Excel", "Communication", "Leadership",
    ],
}

ALL_KNOWN_SKILLS = [skill for group in SKILL_TAXONOMY.values() for skill in group]

SKILL_ALIASES = {
    "html5": "HTML5",
    "html": "HTML",
    "css3": "CSS3",
    "css": "CSS",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "bootstrap 5": "Bootstrap",
    "bootstrap": "Bootstrap",
    "rest apis": "REST API",
    "restful": "REST API",
    "genai": "Generative AI",
    "rag": "RAG",
    "agentic": "Agentic AI",
    "llm": "LLM",
    "llms": "LLM",
    "sql": "SQL",
    "mysql": "MySQL",
    "sqlalchemy": "SQLAlchemy",
    "flask": "Flask",
    "python": "Python",
    "git": "Git",
    "pytest": "Pytest",
    "pandas": "Pandas",
    "figma": "Figma",
    "seo/sem": "SEO",
}

ROADMAP_RESOURCES = {
    "Python": ("Master Python OOP, Generators & Clean Modules", "Build a CLI utility and refactor functions into reusable modules."),
    "Flask": ("Flask Blueprints, Application Factory & Auth", "Split routes into Blueprints with session protection and flash validation."),
    "MySQL": ("Relational Schema Design & Query Tuning", "Create normalized 3NF tables with foreign keys, indexes, and JOIN queries."),
    "SQLAlchemy": ("ORM Relationships & Migrations", "Model 1:N and M:N tables with SQLAlchemy and Alembic migrations."),
    "REST API": ("RESTful JSON Endpoints & Status Codes", "Build GET/POST/PUT/DELETE APIs with clean input validation and JSON errors."),
    "Docker": ("Containerize Flask + MySQL with Docker Compose", "Write a multi-stage Dockerfile and docker-compose.yml for local parity."),
    "Pytest": ("Automated Unit & Integration Testing", "Write pytest fixtures using Flask test_client() to assert status codes and DB writes."),
    "RAG": ("Retrieval-Augmented Generation Pipeline", "Chunk job documents, generate embeddings, and retrieve top-k context before prompting."),
    "Generative AI": ("Structured JSON Prompting & Guardrails", "Design strict JSON schema prompts and handle retries/fallbacks safely."),
    "Agentic AI": ("Multi-Step Tool-Using Agent Loops", "Orchestrate planner and evaluator steps with tool calls and state persistence."),
    "JavaScript": ("Modern ES6+ Async Fetch & DOM State", "Wire fetch() calls to Flask APIs with optimistic UI updates."),
    "Bootstrap": ("Responsive Grid, Modals & Accessibility", "Build mobile-first dashboards with clean spacing and ARIA labels."),
    "Git": ("Branching, Clean Commits & PR Workflows", "Practice feature branches, meaningful commit messages, and README docs."),
}


def extract_pdf_text(file_bytes: bytes, filename: str = "") -> str:
    """Extract clean text from PDF or plain text resume bytes."""
    if not file_bytes:
        return ""
    lower = (filename or "").lower()
    if lower.endswith(".txt"):
        return file_bytes.decode("utf-8", errors="ignore").strip()

    try:
        reader = PdfReader(BytesIO(file_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages).strip()
        if text:
            return text
    except Exception:
        pass

    return file_bytes.decode("utf-8", errors="ignore").strip()


def extract_skills(text: str) -> list[str]:
    """Extract canonical skills found inside resume or job text."""
    if not text:
        return []
    lower = text.lower()
    found: list[str] = []
    seen = set()

    for skill in ALL_KNOWN_SKILLS:
        pattern = r"(?<![a-z0-9])" + re.escape(skill.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, lower):
            if skill not in seen:
                found.append(skill)
                seen.add(skill)

    for alias, canonical in SKILL_ALIASES.items():
        pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
        if re.search(pattern, lower) and canonical not in seen:
            found.append(canonical)
            seen.add(canonical)

    return found


def analyze_resume(resume_text: str) -> dict:
    """Analyze resume text for ATS readiness, strengths, feedback, and skills."""
    cleaned = (resume_text or "").strip()
    skills = extract_skills(cleaned)
    word_count = len(cleaned.split())

    has_email = bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", cleaned))
    has_phone = bool(re.search(r"\b\d{10}\b|\+\d{1,3}[\s-]?\d{8,12}", cleaned))
    has_numbers = len(re.findall(r"\b\d+%|\b\d+\+|\$\d+|\d+\s*(years?|yrs?|projects?|users?)", cleaned.lower()))
    action_verbs = [
        "built", "designed", "developed", "implemented", "created", "led",
        "optimized", "engineered", "automated", "deployed", "architected",
    ]
    verb_hits = sum(1 for v in action_verbs if re.search(rf"\b{v}\b", cleaned.lower()))

    sections_present = [
        sec for sec in ["experience", "education", "skills", "projects", "summary"]
        if re.search(rf"\b{sec}\b", cleaned.lower())
    ]

    score = 32
    score += 12 if has_email and has_phone else (6 if (has_email or has_phone) else 0)
    score += min(24, len(skills) * 3)
    score += min(12, len(sections_present) * 3)
    score += min(10, has_numbers * 4)
    score += min(10, verb_hits * 2)
    if word_count < 60:
        score = max(25, score - 15)
    ats_score = min(98, max(20, score))

    strengths = []
    improvements = []

    if len(skills) >= 5:
        strengths.append(f"Strong technical keyword coverage ({len(skills)} recognized skills detected).")
    else:
        improvements.append("Add specific tools, languages, and frameworks (e.g., Python, Flask, MySQL, Git) in a dedicated Skills section.")

    if has_email and has_phone:
        strengths.append("Clear contact details (email and phone) are present for ATS parsing.")
    else:
        improvements.append("Include both a professional email and phone number at the top of your resume.")

    if has_numbers >= 2:
        strengths.append("Includes quantified achievements and measurable metrics.")
    else:
        improvements.append("Quantify project outcomes (e.g., 'Reduced query time by 35%' or 'Built 9 REST endpoints').")

    if verb_hits >= 3:
        strengths.append("Uses strong engineering action verbs.")
    else:
        improvements.append("Start bullet points with strong action verbs like Built, Designed, Implemented, or Automated.")

    if len(sections_present) < 3:
        improvements.append("Organize content under standard ATS headings: Summary, Skills, Projects, Experience, and Education.")

    return {
        "ats_score": ats_score,
        "word_count": word_count,
        "skills": skills,
        "sections_detected": sections_present,
        "strengths": strengths,
        "improvements": improvements,
    }


def _cosine_similarity(text_a: str, text_b: str) -> float:
    tokens_a = Counter(re.findall(r"[a-z0-9]+", text_a.lower()))
    tokens_b = Counter(re.findall(r"[a-z0-9]+", text_b.lower()))
    if not tokens_a or not tokens_b:
        return 0.0
    common = set(tokens_a.keys()) & set(tokens_b.keys())
    dot = sum(tokens_a[t] * tokens_b[t] for t in common)
    norm_a = math.sqrt(sum(v * v for v in tokens_a.values()))
    norm_b = math.sqrt(sum(v * v for v in tokens_b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def match_jobs_and_gaps(resume_text: str, candidate_skills: list[str], jobs: list) -> list[dict]:
    """Match candidate skills & resume text against real Jobwala MySQL jobs."""
    cand_set = {s.lower(): s for s in candidate_skills}
    results = []

    for job in jobs:
        job_blob = " ".join(
            [
                job.job_name or "",
                job.category_name or "",
                job.job_description or "",
                job.Responsibility or "",
                job.Qualifications or "",
            ]
        )
        req_skills = extract_skills(job_blob)
        matched = [s for s in req_skills if s.lower() in cand_set]
        missing = [s for s in req_skills if s.lower() not in cand_set]

        skill_ratio = (len(matched) / len(req_skills)) if req_skills else 0.5
        text_sim = _cosine_similarity(resume_text or " ".join(candidate_skills), job_blob)
        match_score = round(min(99, max(18, (skill_ratio * 0.72 + text_sim * 0.28) * 100)))

        results.append(
            {
                "job_id": job.id,
                "job_name": job.job_name,
                "category_name": job.category_name,
                "country_name": job.country_name,
                "job_type": job.job_type,
                "min_salary": job.min_salary,
                "max_salary": job.max_salary,
                "match_score": match_score,
                "required_skills": req_skills,
                "matched_skills": matched,
                "missing_skills": missing,
            }
        )

    results.sort(key=lambda item: item["match_score"], reverse=True)
    return results


def build_career_roadmap(target_role: str, missing_skills: list[str]) -> list[dict]:
    """Generate a personalized week-by-week roadmap for missing skills."""
    skills_to_learn = missing_skills[:] if missing_skills else ["Flask", "MySQL", "Pytest", "Docker"]
    tasks = []
    for idx, skill in enumerate(skills_to_learn[:6], start=1):
        title, action = ROADMAP_RESOURCES.get(
            skill,
            (f"Core {skill} Mastery for {target_role}", f"Study official {skill} docs and build a mini-feature using {skill}."),
        )
        tasks.append(
            {
                "week": idx,
                "skill": skill,
                "topic": title,
                "description": action,
                "completed": False,
            }
        )
    return tasks


def get_interview_question(job_name: str, required_skills: list[str], turn_index: int) -> str:
    """Return adaptive role-specific interview questions."""
    primary_skill = required_skills[0] if required_skills else "Python & SQL"
    secondary_skill = required_skills[1] if len(required_skills) > 1 else "REST API design"

    questions = [
        f"Tell me about a project where you used {primary_skill}. What architecture decisions did you make for {job_name}?",
        f"How would you design a secure, scalable workflow using {secondary_skill} and prevent common errors or SQL/security bugs?",
        f"Describe a difficult bug or performance bottleneck you solved recently. How did you debug and verify the fix?",
        f"If you joined our team as a {job_name}, how would you structure testing and collaboration in your first 30 days?",
    ]
    return questions[turn_index % len(questions)]


def evaluate_interview_answer(job_name: str, question: str, answer: str, required_skills: list[str]) -> dict:
    """Evaluate candidate mock interview response with score and constructive feedback."""
    text = (answer or "").strip()
    words = len(text.split())
    lower = text.lower()

    mentioned = [s for s in required_skills if s.lower() in lower]
    has_structure = any(k in lower for k in ["because", "for example", "first", "then", "result", "tested", "designed"])

    score = 4
    if words >= 20:
        score += 2
    if words >= 45:
        score += 1
    if mentioned:
        score += min(2, len(mentioned))
    if has_structure:
        score += 1
    score = min(10, max(2, score))

    tips = []
    if words < 20:
        tips.append("Expand your answer with concrete steps and outcomes (aim for 3–5 clear sentences).")
    if not mentioned and required_skills:
        tips.append(f"Reference key role technologies like {', '.join(required_skills[:3])} to strengthen technical depth.")
    if not has_structure:
        tips.append("Use the STAR structure (Situation, Task, Action, Result) or explain trade-offs explicitly.")

    feedback = (
        f"Strong response for {job_name}! You demonstrated relevant technical context."
        if not tips
        else " ".join(tips)
    )

    return {
        "score": score,
        "mentioned_skills": mentioned,
        "feedback": feedback,
    }
