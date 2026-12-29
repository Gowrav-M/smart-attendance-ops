"""
Google Forms API v1 Service for Quiz & Form Generation.
Uses authorized Google Forms API client to create real Google Forms,
configure quiz settings, add graded multiple-choice questions, and retrieve responder URLs.
"""

from __future__ import annotations

import logging
from typing import Any

from app.services.google.google_forms_auth import get_google_forms_client

logger = logging.getLogger("hermes.google.forms_service")

# Exact test quiz questions specified in requirements
PYTHON_MCQ_QUESTIONS = [
    {
        "title": "Which keyword is used to define a function in Python?",
        "options": ["function", "def", "define", "fun"],
        "correct_answer": "def",
    },
    {
        "title": "Which function displays output in Python?",
        "options": ["input()", "output()", "print()", "display()"],
        "correct_answer": "print()",
    },
    {
        "title": "Which data type represents a mutable sequence?",
        "options": ["tuple", "string", "list", "int"],
        "correct_answer": "list",
    },
    {
        "title": "Which symbol is used to start a single-line comment in Python?",
        "options": ["//", "/*", "#", "--"],
        "correct_answer": "#",
    },
    {
        "title": "What is the output of len(\"Python\")?",
        "options": ["5", "6", "7", "8"],
        "correct_answer": "6",
    },
    {
        "title": "Which syntax creates a Python dictionary?",
        "options": ["[1, 2, 3]", "(1, 2, 3)", "{\"name\": \"Gowrav\"}", "\"name\""],
        "correct_answer": "{\"name\": \"Gowrav\"}",
    },
    {
        "title": "Which operator performs exponentiation in Python?",
        "options": ["^", "**", "//", "%%"],
        "correct_answer": "**",
    },
    {
        "title": "Which data type represents Boolean values?",
        "options": ["bool", "str", "float", "list"],
        "correct_answer": "bool",
    },
    {
        "title": "What is the index of the first element in a Python list?",
        "options": ["0", "1", "-1", "2"],
        "correct_answer": "0",
    },
    {
        "title": "Which list method adds an element to the end of a list?",
        "options": ["insert()", "extend()", "append()", "add()"],
        "correct_answer": "append()",
    },
]


def create_form(title: str, description: str = "") -> dict[str, Any]:
    """
    Creates an empty Google Form and returns its metadata and URLs.
    """
    client = get_google_forms_client()

    body = {
        "info": {
            "title": title,
        }
    }
    form_res = client.forms().create(body=body).execute()
    form_id = form_res.get("formId")

    if description:
        client.forms().batchUpdate(
            formId=form_id,
            body={
                "requests": [
                    {
                        "updateFormInfo": {
                            "info": {"description": description},
                            "updateMask": "description",
                        }
                    }
                ]
            },
        ).execute()

    # Retrieve full form details
    updated_form = client.forms().get(formId=form_id).execute()
    responder_uri = updated_form.get("responderUri", f"https://docs.google.com/forms/d/e/{form_id}/viewform")
    edit_url = f"https://docs.google.com/forms/d/{form_id}/edit"

    return {
        "status": "SUCCESS",
        "form_id": form_id,
        "title": title,
        "description": description,
        "edit_url": edit_url,
        "responder_url": responder_uri,
        "message": f"Successfully created Google Form: '{title}'",
    }


def create_python_mcq_quiz(student_name: str = "Gowrav M") -> dict[str, Any]:
    """
    Creates the official Python Basics MCQ Test Quiz with:
    1. Title: 'Python Basics MCQ Test — Gowrav M'
    2. Description identifying test respondent as Gowrav M.
    3. Quiz mode enabled (quizSettings.isQuiz = True).
    4. Required Student Name question.
    5. Exactly 10 Python MCQ questions, each with 4 options, correct answer key, and 1 point.
    6. Returns verified editing URL and real responderUri.
    """
    client = get_google_forms_client()

    title = f"Python Basics MCQ Test — {student_name}"
    description = (
        f"A short introductory Python knowledge test containing 10 multiple-choice questions. "
        f"Test respondent: {student_name}."
    )

    # Step 1: Create form
    create_res = client.forms().create(body={"info": {"title": title}}).execute()
    form_id = create_res.get("formId")
    logger.info("Created base form ID: %s", form_id)

    # Step 2: Build batchUpdate requests
    # Request 1: Enable Quiz mode
    requests: list[dict[str, Any]] = [
        {
            "updateSettings": {
                "settings": {
                    "quizSettings": {
                        "isQuiz": True
                    }
                },
                "updateMask": "quizSettings.isQuiz"
            }
        },
        {
            "updateFormInfo": {
                "info": {
                    "description": description
                },
                "updateMask": "description"
            }
        },
        # Request 2: Add Student Name question at index 0
        {
            "createItem": {
                "item": {
                    "title": "Student Name",
                    "description": f"Please enter your full name (e.g. {student_name})",
                    "questionItem": {
                        "question": {
                            "required": True,
                            "textQuestion": {
                                "paragraph": False
                            }
                        }
                    }
                },
                "location": {
                    "index": 0
                }
            }
        }
    ]

    # Requests 3-12: Add 10 MCQ Questions (at indices 1 to 10)
    for idx, q in enumerate(PYTHON_MCQ_QUESTIONS, start=1):
        requests.append({
            "createItem": {
                "item": {
                    "title": f"Q{idx}. {q['title']}",
                    "questionItem": {
                        "question": {
                            "required": True,
                            "grading": {
                                "pointValue": 1,
                                "correctAnswers": {
                                    "answers": [
                                        {"value": q["correct_answer"]}
                                    ]
                                }
                            },
                            "choiceQuestion": {
                                "type": "RADIO",
                                "options": [
                                    {"value": opt} for opt in q["options"]
                                ],
                                "shuffle": False
                            }
                        }
                    }
                },
                "location": {
                    "index": idx
                }
            }
        })

    # Step 3: Execute batchUpdate
    logger.info("Executing batchUpdate with %d requests for form %s...", len(requests), form_id)
    batch_res = client.forms().batchUpdate(
        formId=form_id,
        body={"requests": requests}
    ).execute()
    logger.info("batchUpdate response received with %d replies", len(batch_res.get("replies", [])))

    # Step 4: Verify form via forms().get()
    verified_form = client.forms().get(formId=form_id).execute()
    items = verified_form.get("items", [])
    responder_uri = verified_form.get("responderUri")
    edit_url = f"https://docs.google.com/forms/d/{form_id}/edit"
    is_quiz = verified_form.get("settings", {}).get("quizSettings", {}).get("isQuiz", False)

    # Verification checks
    total_mcqs = sum(1 for it in items if "choiceQuestion" in it.get("questionItem", {}).get("question", {}))
    total_points = sum(
        it.get("questionItem", {}).get("question", {}).get("grading", {}).get("pointValue", 0)
        for it in items
    )

    return {
        "status": "SUCCESS",
        "form_id": form_id,
        "title": title,
        "description": description,
        "test_respondent": student_name,
        "is_quiz": is_quiz,
        "total_items": len(items),
        "student_name_field": any(it.get("title") == "Student Name" for it in items),
        "total_mcqs": total_mcqs,
        "total_points": total_points,
        "edit_url": edit_url,
        "responder_url": responder_uri,
        "message": (
            f"Successfully created Python Basics MCQ Quiz with 10 questions for {student_name}.\n"
            f"Responder URL: {responder_uri}\n"
            f"Edit URL: {edit_url}"
        ),
    }


def get_form_details(form_id: str) -> dict[str, Any]:
    """
    Retrieves and inspects a Google Form by ID.
    """
    client = get_google_forms_client()
    form = client.forms().get(formId=form_id).execute()

    items = form.get("items", [])
    is_quiz = form.get("settings", {}).get("quizSettings", {}).get("isQuiz", False)

    summary_items = []
    for it in items:
        q_item = it.get("questionItem", {})
        q = q_item.get("question", {})
        summary_items.append({
            "title": it.get("title"),
            "required": q.get("required", False),
            "type": "CHOICE" if "choiceQuestion" in q else "TEXT",
            "point_value": q.get("grading", {}).get("pointValue", 0),
        })

    return {
        "status": "SUCCESS",
        "form_id": form.get("formId"),
        "title": form.get("info", {}).get("title"),
        "description": form.get("info", {}).get("description"),
        "responder_url": form.get("responderUri"),
        "edit_url": f"https://docs.google.com/forms/d/{form_id}/edit",
        "is_quiz": is_quiz,
        "item_count": len(items),
        "items": summary_items,
    }


def list_form_responses(form_id: str) -> dict[str, Any]:
    """
    Retrieves responses submitted to a Google Form.
    """
    client = get_google_forms_client()
    try:
        resp = client.forms().responses().list(formId=form_id).execute()
        responses = resp.get("responses", [])
        return {
            "status": "SUCCESS",
            "form_id": form_id,
            "response_count": len(responses),
            "responses": responses,
        }
    except Exception as exc:
        return {
            "status": "ERROR",
            "form_id": form_id,
            "error": str(exc),
            "message": f"Could not list responses: {exc}",
        }
