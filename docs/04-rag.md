# Step 4: RAG

Goal: answer rules questions from documents, show the source, and say "I don't know" when nothing fits.

## 1. The pipeline

**Once:** 25 Wikipedia articles -> split into 474 chunks -> embed -> store in Chroma.
**Each question:** embed the question -> find close chunks -> too far away? stop -> combine with keyword results ->
5 passages go to the LLM -> answer with the source.

- A **chunk** is a small passage, here up to 900 characters within one section. The embedding model cuts off longer
  text, and a small chunk has one clear meaning.
- An **embedding** is a list of 384 numbers for a text's meaning. Similar meanings get similar numbers.
- **Cosine distance** measures how far apart two meanings are. 0 is the same.

## 2. Hybrid search

Meaning search failed on "What is overstepping?" because it did not know the word. Keyword search (**BM25**) finds
exact words, and scores rare ones higher. We merge both lists with **reciprocal rank fusion**: a passage near the top
of both lists wins.

| Held-out questions | Right article | Silent when nothing fits |
|---|---|---|
| Meaning only | 8 of 12 | 6 of 6 |
| **With keywords** | **10 of 12** | **6 of 6** |

The distance limit (0.62) was chosen on a different set of 16 questions. These are small sets, so treat the numbers
as a guide.

## 3. Two gates for "I don't know"

1. Code: if the closest chunk is further than 0.62, return nothing.
2. LLM: if the passages do not answer the question, say so. This catches cases gate 1 misses, such as the offside
   rule in football, which looks a bit like cricket text.

## 4. Interview questions

**Why SQL for stats and RAG for rules?** Stats need exact sums over thousands of rows. Rules need one matching passage.

**Why not fine-tune?** Documents can change without retraining, and RAG can show its source.

**How do you choose a chunk size?** It must fit the embedding model and hold one idea. Then test sizes on real questions.

**How do you evaluate RAG?** In two parts. Did search find the right passage? Does the answer stick to it? If the first
fails, a better LLM will not help.

**Why Wikipedia and not the official Laws?** The Laws are copyrighted by the MCC. Wikipedia allows reuse with credit.
The cost is that it can be wrong or out of date, so every file records its version.

## 5. How to optimise it

Re-order the top 20 with a **reranker** model, let the LLM rewrite the question first, try a larger embedding model,
and grow the test set. Change one thing at a time and run `python -m evals.rag_eval`.
