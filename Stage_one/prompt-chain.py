import os
from typing import List
from openai import OpenAI
from dotenv import load_dotenv  # ← Must be imported

load_dotenv()  # ← Must be called BEFORE using os.getenv()

# Initialize OpenAI client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
print("API Key loaded:", os.getenv("OPENAI_API_KEY") is not None)

# Define the system context (optional but helpful)
SYSTEM_PROMPT = (
    "You are a helpful and precise banking customer support assistant. "
    "Always respond concisely, truthfully, and only with the requested output format."
)

def _call_llm(prompt: str, temperature: float = 0.0) -> str:
    """Helper to call the LLM with a given prompt."""
    response = client.chat.completions.create(
        model="gpt-4o-mini",  # or "gpt-4o" for higher accuracy
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ],
        temperature=temperature,
        max_tokens=300
    )
    return response.choices[0].message.content.strip()

def run_prompt_chain(query: str) -> List[str]:
    """
    Executes a 5-step LLM-powered prompt chain for bank customer support.
    Returns a list of 5 strings representing each step's output.
    """
    # Step 1: Interpret intent
    prompt1 = f"""
Paraphrase the customer’s message in your own words to clearly express their core request or concern. 
Focus only on what they are trying to achieve or report.

Customer message: "{query}"
"""
    intent = _call_llm(prompt1)

    # Step 2: Map to possible categories
    categories = [
        "Account Opening", "Billing Issue", "Account Access", "Transaction Inquiry",
        "Card Services", "Account Statement", "Loan Inquiry", "General Information"
    ]
    prompt2 = f"""
Based on the following interpreted intent, list all relevant categories from this set: {categories}.
Only include plausible matches. For each, briefly justify why it might apply.

Interpreted intent: "{intent}"
"""
    candidates_raw = _call_llm(prompt2)

    # Step 3: Choose best category
    prompt3 = f"""
From the candidate categories and justifications below, select the SINGLE most appropriate category 
that best matches the customer's primary need. Return ONLY the category name—nothing else.

Candidates:
{candidates_raw}
"""
    chosen_category = _call_llm(prompt3, temperature=0.0)

    # Force safety: ensure it's a valid category
    if chosen_category not in categories:
        # Fallback: pick first candidate or default
        chosen_category = "General Information"

    # Step 4: Extract additional details
    prompt4 = f"""
For a banking request in the category "{chosen_category}", identify what specific information is needed 
to resolve it (e.g., transaction date, amount, card type, account number). 

If the original customer message already includes any of these, quote them. 
If not, state what is missing.

Original message: "{query}"
"""
    details = _call_llm(prompt4)

    # Step 5: Generate a short response
    prompt5 = f"""
Compose a polite, concise, and helpful reply to the customer based on:
- Category: {chosen_category}
- Available details: {details}

If critical information is missing, ask for it clearly. 
Otherwise, confirm understanding or provide next steps.

Keep the reply under 3 sentences.
"""
    response = _call_llm(prompt5)

    return [
        intent,
        candidates_raw,
        chosen_category,
        details,
        response
    ]

if __name__ == "__main__":
    # Example customer message
    customer_query = "I noticed an unauthorized charge of $299 on my card yesterday."

    print("🔍 Running prompt chain...\n")
    results = run_prompt_chain(customer_query)

    steps = [
        "1. Interpreted Intent",
        "2. Candidate Categories",
        "3. Chosen Category",
        "4. Required Details",
        "5. Final Response"
    ]

    for title, output in zip(steps, results):
        print(f"\n{title}:")
        print("-" * 40)
        print(output)