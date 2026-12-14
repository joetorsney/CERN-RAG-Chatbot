# Retrieval evaluation

I compared three ways of retrieving chunks from the CMS Physics Analysis Summaries: keyword search (BM25), vector search, and a hybrid of the two. This only covers retrieval. I haven't evaluated the generated answers yet.

## Method

### Corpus

About 2,000 CMS Physics Analysis Summaries, harvested from the INSPIRE literature API (report numbers matching `CMS-PAS*`) and downloaded as PDFs.

### Chunking

Text is extracted from each PDF with pypdf, page by page, as plain text. This loses the layout, so tables, plot axis labels and equations come out as loose lines mixed in with the prose.

The text is then split into sections at lines that look like headings: a section number followed by a capitalised title ("3 Trigger Efficiency", "4.1 Sample Composition"), an appendix letter and title, or "Abstract" and "References". Plot labels and table cells can look a lot like headings, so a match is rejected if, for example, it ends in a page number, contains a full stop, comma or symbols like "/" and "<", or is all capitals. Anything before the first heading becomes its own section. I drop the references, acknowledgements and bibliography, and any section with less than 50 characters of text, since those are almost always misread headings.

Each section is split into chunks of 512 tokens with 64 tokens of overlap, so a chunk never spans two sections. Chunk sizes were counted with the Qwen3-Embedding-0.6B tokenizer, left over from an earlier embedding model, so they're approximate in OpenAI's tokens. This only affects how long the chunks are. Every chunk is well within the embedding model's input limit, and all three retrievers search the same chunks, so the comparison isn't affected. I'll switch to OpenAI's tokenizer the next time I re-chunk. When a chunk is embedded, the paper's title and the section heading are added to the start of it, so a chunk from the middle of a long section still carries what it's about. Only the chunk itself is stored as text, so BM25 doesn't see the title or heading.

The first chunk of most papers is just the cover page: the CDS header, report number, contact address and title. Because these chunks are short and contain the whole title, both BM25 and vector search kept ranking them near the top for any question about that paper. I now exclude them at query time by skipping any chunk that starts with "Available on the CERN CDS information server", which doesn't change any chunk ids, so the test set is still valid. It barely changed hit rate, but it stops empty chunks taking up space in the model's context.

### Retrievers

| Retriever | How it works |
| --- | --- |
| Dense | Cosine similarity over embeddings from OpenAI `text-embedding-3-small` at 1024 dimensions, stored in PostgreSQL with pgvector |
| BM25 | Keyword search with pg_textsearch |
| Hybrid | Top 50 candidates from each of the above, merged with Reciprocal Rank Fusion (constant 60) |

Each retriever returns 5 chunks.

### Test set

The test set has 100 questions. To make it, I sampled random chunks (at most one per paper) and had an LLM (gpt-6.2-sol) write a question each chunk answers, skipping chunks with no real content like plot axis labels. Each question is either "exact", reusing the wording of the source text (15 questions), or "paraphrased" (85 questions). I expected exact questions to suit BM25 and paraphrased ones to suit vector search.

### Metrics

Each question has one source chunk. I report hit rate (how often the source chunk is in the top 5) and MRR (the mean of 1/rank, counting 0 when it's missing), both at chunk level and at paper level, where any chunk from the source paper counts. Chunk level is the one that matters for the chatbot, since it needs the passage with the answer in it, not just the right paper.

## Results

| Retriever | Chunk hit rate | Chunk MRR | Paper hit rate | Paper MRR |
| --- | --- | --- | --- | --- |
| Dense | 0.650 | 0.506 | 0.800 | 0.706 |
| BM25 | 0.670 | 0.516 | 0.830 | 0.695 |
| Hybrid (RRF) | **0.800** | **0.602** | **0.910** | **0.767** |

Chunk-level misses by question style:

| Retriever | Exact (15) | Paraphrased (85) |
| --- | --- | --- |
| Dense | 7 (47%) | 28 (33%) |
| BM25 | 7 (47%) | 26 (31%) |
| Hybrid (RRF) | 5 (33%) | 15 (18%) |

## Discussion

Hybrid search is clearly ahead. It finds the source chunk for 80 of the 100 questions, compared with 65 for dense and 67 for BM25, and ranks it higher on average too. Dense and BM25 tend to fail on different questions, so combining them recovers a lot of each other's misses. On paraphrased questions hybrid misses 15, about half as many as either method on its own.

I wouldn't read anything into dense vs BM25. With 100 questions, a hit rate around 0.65 has an uncertainty of roughly ±9 points, so a 2-point difference is noise. Hybrid's 13 to 15 point lead is well outside that.

The exact questions surprised me. I expected BM25 to do well on them, but every method missed them more often than the paraphrased ones. There are only 15, so it could be chance, but it might also mean the generator's "exact" questions aren't as close to the source wording as intended. I'd want to look at them properly before saying anything about which retriever suits which kind of question.

The gap between paper level (0.91) and chunk level (0.80) points at the main remaining problem: hybrid often finds the right paper but the wrong passage.

### Failure analysis

Going through the failed questions, I kept seeing three problems. This question shows all of them:

> In the CMS search for large extra dimensions in the dimuon channel at √s = 7 TeV, how large was the signal PDF uncertainty at a dimuon invariant mass of 1 TeV/c²?

First, near-duplicate papers. CMS often publishes an updated analysis under the same title once more data comes in. The corpus has two 7 TeV papers with this title and an 8 TeV follow-up with almost the same wording, and three of the five results came from the wrong ones. Sometimes the question doesn't say enough to tell the papers apart, so the label is arguably ambiguous.

Second, units. The question says "1 TeV/c²" but the paper says "Mµµ = 1000 GeV/c2". The generator converted the units when paraphrasing, so the most specific part of the question shares no words with the answer and BM25 has nothing to match on.

Third, the answer is a single sentence in a chunk that's mostly about other systematic uncertainties, which dilutes its embedding. Hybrid actually retrieved the next chunk along, which starts with the end of the answer sentence but not the number. So it was a near miss, caused by where the chunk boundary happened to fall.

## Limitations

The questions are LLM-generated, so they may not look much like what real users would ask. Each question has a single labelled chunk, and if a different chunk also answers it, that still counts as a miss, so the chunk-level hit rate is really a lower bound. 100 questions is a small sample (about ±9 points on each hit rate), and only 15 of them are exact questions. And as above, this is retrieval only.

## Next steps

Roughly in the order I'd try them:

- A cross-encoder reranker over hybrid's top 50. It reads the question and chunk together, so it should be better at spotting a one-sentence answer in a long chunk.
- Passing the neighbouring chunks to the model along with each retrieved chunk, so near misses like the one above still give it the answer.
- Parsing collision energy, year and report number from titles and using them as filters, so "7 TeV" acts as a constraint rather than one keyword among many.
- Linking analyses that supersede earlier ones, so the chatbot can prefer the latest result or say there's more than one.
- Smaller or section-aware chunks.
- A better test set: have the generator include details that identify the paper and keep units as written, and check a sample by hand.
- Evals for the generated answers and their citations.
- Running the retrieval eval in CI on a fixed subset, failing the build if hit rate drops.