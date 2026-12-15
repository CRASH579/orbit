"""Hand-authored practice for the teaching modules, interview workbook and phase gates."""

from collections import defaultdict
from random import Random

MODULES = defaultdict(list)
ACTIVITIES = {}


def choice(question, correct, wrong, hint, feedback, page=None):
    options = [correct, *wrong]
    Random(question).shuffle(options)
    return dict(type="choice", question=question, options=options, answer=correct, hint=hint,
                feedback=feedback, page=page)


def order(question, steps, hint, feedback, page=None):
    shuffled = list(steps)
    Random(question).shuffle(shuffled)
    if shuffled == list(steps):
        shuffled.reverse()
    return dict(type="order", question=question, options=shuffled, answer=steps, hint=hint,
                feedback=feedback, page=page)


def number(question, answer, hint, feedback, page=None):
    return dict(type="number", question=question, answer=answer, hint=hint, feedback=feedback, page=page)


def coding(question, starter, tests, hint, feedback):
    return dict(type="python", question=question, starter=starter, tests=tests, hint=hint, feedback=feedback)


def written(question, rubric, hint, feedback, page=None):
    return dict(type="work", question=question, rubric=rubric, hint=hint, feedback=feedback, page=page)


def lesson(unit, key, page, title, minutes, explanation, *steps, end=None, kind="Theory"):
    MODULES[unit].append((key, page, end or page, title, minutes, kind))
    ACTIVITIES[key] = {"explanation": explanation, "steps": list(steps)}


def lab(unit, code, page, end, title, goal, checks):
    lesson(unit, "lab-" + code, page, title, 45, goal,
           written("Add your implementation or a link to it, then record the result of your run.", checks,
                   f"Use Lab {code.upper()} on page {page:,}. Write down the smallest input that could expose an error.",
                   "Compare the observed result with the expected one. Save the input, code and measurement together."),
           end=end, kind="Lab")


lesson(1, "route", 1, "Chart your learning path", 8,
       "A good test of a concept is whether you can use it in a new setting. The guide moves from a derivation to a working implementation, then asks you to defend it in an interview.",
       order("Arrange the guide’s four steps in the order you’d use them.",
             ["Work through the theory", "Build and test the lab", "Read the chapters and papers", "Tackle an interview problem"],
             "Start with the derivation. Try the code before the longer reading.",
             "The lab brings out gaps you can investigate in the reading. The interview tests whether you can transfer the idea."),
       choice("You just derived a gradient. What would give you the strongest next check?",
              "Compare your implementation with finite differences on a tiny input.",
              ["Reread the derivation twice.", "Benchmark the model on a larger GPU."],
              "An independent numerical estimate can expose a sign error.",
              "A small numerical check can catch mistakes in a hand-coded backward pass."), kind="Orientation")
lesson(1, "device", 2, "Set up a repeatable lab", 12,
       "The first lab needs a repeatable way to choose its compute device. A Python function can make that decision testable even on a machine with no accelerator.",
       coding("Return 'cuda' when CUDA is available, otherwise 'mps' when MPS is available. Fall back to 'cpu'.",
              "def device(cuda, mps):\n    return 'cpu'\n",
              ["device(False, False) == 'cpu'", "device(False, True) == 'mps'",
               "device(True, False) == 'cuda'", "device(True, True) == 'cuda'"],
              "Check cuda first, then mps. Return a string in each branch.",
              "The test with both flags set checks the priority rule. In a real lab the two flags come from PyTorch."),
       kind="Python")
lesson(3, "atlas", 3, "Navigate the research library", 10,
       "Use the catalog to decide which source can answer a particular question. A textbook can explain a method in detail, while a paper can tell you how its authors tested a claim.",
       choice("You need a formal argument about convexity and duality. Which reference should you open?",
              "Boyd and Vandenberghe, Convex Optimization",
              ["Sutton and Barto, Reinforcement Learning", "Fleuret, The Little Book of Deep Learning"],
              "Look for KKT conditions in the reference list.", "The catalog points to chapters 2–5 for convexity, duality and KKT conditions.", 3),
       choice("A team needs to transcribe noisy speech. Which pair of papers belongs in its reading list?",
              "Whisper and Conformer", ["DPO and PPO", "ResNet and AlexNet"], "Look at the speech group in Phase 8.",
              "Whisper studies large-scale speech recognition. Conformer combines convolutions and attention for speech.", 5),
       end=5, kind="Orientation")
lesson(6, "three-passes", 6, "Read a paper in three passes", 15,
       "Keshav gives each reading pass a different job. Start by deciding whether a paper deserves your time. Then examine its evidence. Finally, try to reconstruct the work yourself.",
       order("Put the three passes in order.",
             ["Scan the abstract, headings and conclusion", "Inspect figures and the supporting evidence", "Reconstruct the method and assumptions"],
             "A quick survey comes first. The hardest pass tests what you can reproduce.",
             "The first pass checks relevance, the second checks understanding and the third exposes hidden assumptions."),
       choice("In a second pass you find a chart without uncertainty estimates. What should you do?",
              "Note the missing evidence and check how the measurements were made.",
              ["Treat the bars as exact because the figure is published.", "Skip the chart until you can reproduce the entire study."],
              "Look at Keshav’s guidance on figures, axes and error bars.", "Plots can hide important assumptions about how the data were collected.", 7),
       end=8, kind="Paper")

lesson(9, "gradients", 9, "Backpropagation through a linear layer", 15,
       "For Z = XW + b, the upstream gradient G has the shape of Z. The weight gradient sums each input feature’s contribution over the batch.",
       choice("X has shape (32, 128) and G has shape (32, 64). Which expression produces the weight gradient?",
              "XᵀG", ["XGᵀ", "GᵀX", "GX"], "The result must have the same shape as W.",
              "Xᵀ is 128 × 32. Its product with G is 128 × 64, the shape of W."),
       coding("Use NumPy to return the gradient of the shared bias for a 2-D batch of upstream gradients.",
              "import numpy as np\n\ndef bias_grad(grad):\n    return grad\n",
              ["np.array_equal(bias_grad(np.array([[1., 2.], [3., 4.]])), [4., 6.])",
               "np.array_equal(bias_grad(np.array([[3., 5., 8.]])), [3., 5., 8.])"],
              "The same bias is broadcast to every example. Sum over the batch axis.",
              "Summing axis 0 accumulates every example’s contribution to each output coordinate."), kind="Python")
lesson(9, "low-rank", 9, "Count the cost of a low-rank update", 12,
       "A rank-r update can be written as the product of two thin matrices. Count the entries in each factor to estimate the trainable parameter budget.",
       number("For a 512 × 256 weight matrix and rank 8, how many parameters do the two factors contain?",
              6144, "Add 512 × 8 and 8 × 256.", "The factors use 6,144 entries. A dense update would use 131,072."))
lesson(9, "likelihood", 9, "Likelihood, priors and information", 15,
       "A prior changes a likelihood objective into a posterior objective. In prediction, cross-entropy measures the average cost of coding outcomes with the predicted distribution.",
       choice("What happens to the MAP estimate when the prior is a positive constant over the feasible parameters?",
              "It shares the likelihood maximizers.", ["It always becomes zero.", "It always becomes the posterior mean."],
              "A constant multiplier preserves the ordering of positive likelihoods.", "The log prior adds the same constant to each feasible objective."),
       number("Cross-entropy is 0.693 nats and entropy is 0.500 nats. What is KL divergence in nats?",
              .193, "Subtract H(p) from H(p, q).", "The mismatch penalty is 0.193 nats.", 10), end=10)
lesson(11, "bias-variance", 11, "Bias, variance and regularization", 10,
       "With squared loss, a flexible estimator can fit training examples closely yet vary wildly when the sample changes.",
       choice("Training error is tiny, but predictions swing between bootstrap samples. What should you investigate first?",
              "High variance", ["Purely irreducible noise", "A model that predicts the same constant on every sample"],
              "Look at how the fitted function changes when you change the training set.", "Regularization can reduce variance at the price of some bias."))
lesson(11, "boosting", 11, "Compute an XGBoost leaf weight", 10,
       "The local quadratic approximation uses the sum of gradients G, the sum of Hessians H and an L2 penalty λ. Minimize it by taking one derivative.",
       number("G = 12, H = 5 and λ = 1. With no other penalty, what is the optimal leaf weight?", -2,
              "Solve G + (H + λ)w = 0.", "The weight is −G / (H + λ), so the update is −2."))
lesson(11, "calibration", 11, "Choose a metric for rare events", 10,
       "Ranking, calibration and the cost of a decision are different questions. A rare-event classifier can have high accuracy while missing nearly every positive.",
       choice("Of 1,000 cases scored near 0.8, only 430 are positive. Which property does this directly challenge?",
              "Calibration", ["The size of the training set", "Ranking across all thresholds"],
              "Compare predicted probability with observed frequency.", "The observed rate is 43%, far from the forecast of about 80%."))
lesson(11, "sql", 11, "Build point-in-time features", 15,
       "A training row should contain only information available at prediction time. A time-aware join and a window partition help enforce that boundary.",
       choice("Which SQL condition keeps future events out of the feature history for each customer?",
              "events.customer_id = sample.id AND events.at < sample.prediction_time",
              ["events.customer_id = sample.id", "events.at > sample.prediction_time"],
              "Bound both the entity and the time.", "The per-row cutoff avoids using later behavior to predict earlier outcomes."), end=12)
lab(13, "1a", 13, 14, "Build a scalar autograd engine", "Build the backward graph, train the MLP and compare the analytical gradient with a numerical estimate.",
    ["Include a repeated operand such as x × x.", "Report a finite-difference error.", "Record the classifier score and random seed."])
lab(13, "1b", 14, 15, "Calibrate a tabular model", "Use held-out predictions to select a threshold for a stated error cost.",
    ["Fit preprocessing inside each fold.", "Record out-of-fold PR-AUC and calibration.", "Compare two thresholds under the same costs."])
lab(13, "1c", 15, 15, "Audit four data leaks", "Find where validation information could enter training and move each operation behind the split.",
    ["Describe all four leaks.", "State the split boundary for each fix.", "Show a test that would catch a recurrence."])

lesson(622, "initialization", 622, "Choose a stable initialization", 10,
       "ReLU discards negative pre-activations. Under the usual independence and symmetry assumptions, He initialization compensates for the lost second moment.",
       number("A ReLU layer has fan-in 200. What weight variance does He initialization use?", .01,
              "Divide two by the fan-in.", "The variance is 2 / 200 = 0.01. The standard deviation is 0.1."))
lesson(622, "normalization", 622, "Distinguish the normalization axes", 10,
       "LayerNorm centers and scales features within a sample. RMSNorm scales by the root mean square without the centering step.",
       choice("Which operation distinguishes LayerNorm from RMSNorm?", "Subtracting the feature mean",
              ["A learned scale", "Using an epsilon for stability"], "Look at the numerator before division.", "RMSNorm keeps the uncentered input."),
       coding("Implement RMSNorm without a learned scale. Return an array of the same shape, normalizing each row independently.",
              "import numpy as np\n\ndef rms_norm(x, eps=1e-6):\n    return x\n",
              ["x = np.array([[3., 4.], [0., 0.]])\nnp.allclose(rms_norm(x), [[0.848528, 1.131371], [0, 0]])",
               "np.allclose(rms_norm(np.array([[-1., 1.]]), 3), [[-0.5, 0.5]])"],
              "Take the mean of the squares along the last axis, keeping that dimension. Add epsilon before taking the square root.",
              "The first vector is divided by √(12.5 + ε). The added epsilon also makes a zero vector safe."), kind="Python")
lesson(622, "adamw", 622, "Separate weight decay from gradients", 10,
       "Adam rescales coordinates using moment estimates. An L2 term inside that gradient gets rescaled too.",
       choice("What does AdamW decouple from the adaptive moment update?", "Weight decay", ["Bias correction", "Batch size"],
              "Think about how a penalty changes when divided by the second moment.", "AdamW applies the shrinkage as a separate parameter update."))
lesson(622, "elbo", 622, "Trace the two terms of the ELBO", 15,
       "Variational training trades off reconstruction quality against divergence between the approximate posterior and the prior.",
       choice("If the approximate posterior equals the prior, what is its KL term?", "Zero", ["One nat", "Negative infinity"],
              "A distribution has no mismatch with itself.", "KL(q ∥ q) is zero. The reconstruction term can still be poor."), end=623)
lab(624, "2a", 624, 624, "Test normalization and AdamW", "Compare your implementations against framework operations on identical inputs.",
    ["Compare training and evaluation behavior.", "Check normalization outputs at a stated tolerance.", "Compare one optimizer update."])
lab(624, "2b", 624, 625, "Diagnose a residual network", "Use a tiny overfit experiment to isolate training bugs.",
    ["Record the initial loss.", "Plot or report tiny-batch loss.", "Inspect gradient norms before and after clipping."])
lab(624, "2c", 625, 625, "Train a miniature VAE", "Check the sampling path and the two contributions to the objective.",
    ["Show the reparameterization.", "Report reconstruction and KL separately.", "Inspect at least one generated example."])

lesson(2360, "decoder", 2360, "Size a grouped-query KV cache", 15,
       "Several query heads can share one set of keys and values. For storage, count the KV heads and both tensors.",
       number("For 8 KV heads of width 64 in FP16, how many bytes do K and V occupy per token per layer?", 2048,
              "Multiply 2 tensors × 8 heads × 64 values × 2 bytes.", "That is 2,048 bytes. Query activations do not persist in the cache."),
       coding("Compute the total bytes in the key and value caches. Assume a dense batch and no padding or allocation overhead.",
              "def cache_bytes(batch, length, layers, kv_heads, width, bytes_per_value):\n    return 0\n",
              ["cache_bytes(1, 1, 1, 8, 64, 2) == 2048", "cache_bytes(2, 16, 3, 4, 32, 1) == 24576",
               "cache_bytes(1, 0, 32, 8, 64, 2) == 0"],
              "Start with the cost of one token in one layer. Count those blocks across the batch.",
              "Length and batch size multiply the same per-token cost. Grouped-query attention reduces that cost through the number of KV heads."), kind="Python")
lesson(2360, "compute", 2360, "Budget pretraining compute", 12,
       "For a dense decoder, a common first estimate of training work is 6ND FLOPs. N counts parameters and D counts training tokens.",
       number("For 2 billion parameters and 10 billion tokens, how many exaFLOPs of total work does 6ND estimate?", 120,
              "One exaFLOP here means 10¹⁸ floating-point operations.", "6 × 2 × 10 = 120 exaFLOPs of work."), end=2361)
lab(2362, "3a", 2362, 2363, "Implement a small decoder", "Compare full-sequence logits against cached decoding and test that later tokens cannot change an earlier prediction.",
    ["Trace RoPE and grouped-query shapes.", "Report cached versus uncached error.", "Verify the causal mask on a small sequence."])
lab(2362, "3b", 2363, 2364, "Route tokens through sparse experts", "Measure how the top-two router divides tokens among experts.",
    ["Check the number of dispatched token copies.", "Report the load per expert.", "Show how you combine the selected outputs."])
lab(2362, "3c", 2364, 2364, "Estimate model FLOP utilization", "Compare achieved compute with the hardware’s advertised peak at the same precision.",
    ["Report parameters and tokens per second.", "Use consistent FLOP units.", "Explain one source of idle time."])

lesson(3282, "roofline", 3282, "Read a GPU roofline", 15,
       "Arithmetic intensity is work per byte moved. Memory bandwidth times arithmetic intensity bounds the throughput memory can support.",
       number("At 2 TB/s and 20 FLOPs per byte, what is the bandwidth ceiling in TFLOP/s?", 40,
              "Use decimal units for both tera quantities.", "2 × 20 gives 40 TFLOP/s before applying the compute ceiling."))
lesson(3282, "softmax", 3282, "Update an online softmax", 15,
       "A larger running maximum changes the normalization of all previous terms. Rescale their sum before incorporating the new block.",
       choice("The running maximum moves from m to M. How do you rescale the previous exponential sum?",
              "Multiply by exp(m − M)", ["Multiply by exp(M − m)", "Divide by M"],
              "The old terms must shrink when the reference maximum increases.", "Each exp(x − m) becomes exp(x − m) × exp(m − M)."),
       coding("Combine two blocks’ (maximum, normalized exponential sum) pairs into a single stable pair.",
              "from math import exp\n\ndef combine(m1, s1, m2, s2):\n    return m1, s1\n",
              ["combine(3, 1, 3, 2) == (3, 3)", "m, s = combine(1000, 1, 1001, 2)\nm == 1001 and abs(s - (2 + exp(-1))) < 1e-9",
               "m, s = combine(50, 2, -50, 1)\nm == 50 and abs(s - 2) < 1e-9"],
              "Choose the larger maximum before calling exp. Neither exponent needs to be positive.",
              "The two sums are now measured against the same maximum. The large-logit case would overflow a naïve exponential."), end=3283, kind="Python")
lesson(3284, "parallel", 3284, "Choose a parallelism strategy", 12,
       "Data parallel workers see different examples. Tensor parallel workers split the arithmetic inside a layer.",
       choice("A single matrix operation is split by output columns across devices. Which strategy is that?",
              "Tensor parallelism", ["Data parallelism", "Pipeline parallelism"],
              "The devices share one layer.", "Tensor parallelism splits the work inside the layer. Pipeline parallelism assigns whole stages."))
lesson(3284, "serving", 3284, "Cut KV cache fragmentation", 12,
       "Paged attention maps logical token blocks to physical storage blocks. Sequences can grow without one large contiguous reservation.",
       choice("Which serving waste does block allocation address directly?", "Unused space reserved for unknown sequence lengths",
              ["Tokenizer vocabulary size", "The number of model layers"], "Think about memory reserved for future tokens.",
              "Allocating blocks as a sequence grows can limit unused tail capacity."), end=3285)
lab(3286, "4a", 3286, 3286, "Plan cluster memory", "Build a table of memory by model state for two different parallel layouts.",
    ["Separate weights, gradients, optimizer and activations.", "Apply the right sharding factor to each.", "Record a per-device estimate."])
lab(3286, "4b", 3286, 3287, "Check tiled attention against a reference", "Implement online softmax and compare it to dense attention.",
    ["Include a block that changes the running maximum.", "Test a partial last block.", "Report maximum absolute error."])
lab(3286, "4c", 3287, 3287, "Benchmark an inference deployment", "Capture the exact model, precision, workload and serving configuration for a small trial.",
    ["Describe the memory-saving configuration.", "Report time to first token and steady-state throughput.", "Identify the limiting resource."])

lesson(3403, "bellman", 3403, "Compute a Bellman target", 12,
       "A nonterminal target combines an immediate reward with the discounted value of the next state.",
       number("Reward = 2, next value = 5, discount = 0.8. What is the one-step target?", 6,
              "Use r + γV(next).", "2 + 0.8 × 5 = 6. A terminal transition would omit the second term."),
       coding("Return all discounted returns in time order. Each reward belongs to one step of the same episode.",
              "def returns(rewards, gamma):\n    return rewards\n",
              ["returns([], 0.9) == []", "returns([1, 2, 4], 0.5) == [3, 4, 4]", "returns([2, -1, 1], 1) == [2, 0, 1]",
               "returns([1, -1], 0) == [1, -1]"],
              "Walk backwards. The last reward has no future term.",
              "Each result is the immediate reward plus gamma times the result one step ahead."), kind="Python")
lesson(3403, "alignment", 3403, "Distinguish preference objectives", 15,
       "DPO uses preferred and rejected completions with log probabilities relative to a reference policy. PPO instead optimizes a clipped policy objective on rollouts.",
       choice("Which pair is the essential signal for a standard DPO training example?",
              "A chosen and a rejected response to the same prompt", ["Two randomly sampled unrelated prompts", "A token count and an inference latency"],
              "Both completions need a common context.", "The objective compares the relative likelihood of two completions for one prompt."), end=3404)
lab(3405, "5a", 3405, 3405, "Train a corridor agent", "Log returns and compare a learned policy with a simple baseline.",
    ["Specify the reward and terminal condition.", "Show returns across several seeds.", "Explain how the baseline changes variance."])
lab(3405, "5b", 3406, 3406, "Compute masked preference losses", "Inspect the log-probability sums on chosen and rejected completions.",
    ["Exclude prompt and padding tokens.", "Compare swapped preferences.", "Handle a group with zero reward variance."])

lesson(4739, "retrieval", 4739, "Fuse lexical and dense results", 15,
       "Reciprocal rank fusion combines rankings even when the underlying similarity scores use different scales.",
       coding("Implement reciprocal rank fusion for one item. Ranks start at 1. Ignore lists where the item is absent (None).",
              "def rrf(ranks, k=60):\n    return 0.0\n",
              ["abs(rrf([1, 2], 0) - 1.5) < 1e-9", "rrf([None, None]) == 0", "abs(rrf([1, None]) - 1/61) < 1e-9"],
              "Add 1 / (k + rank) for each present rank.", "The reciprocal discounts lower positions. Missing items contribute zero."), kind="Python")
lesson(4739, "agents", 4739, "Design a reliable tool workflow", 12,
       "A fixed workflow can enforce checks around a model’s decisions. A tool call that changes state needs explicit validation and a retry policy.",
       choice("A tool timed out after a booking request. What is the best next move?", "Reconcile the booking using the original operation ID.",
              ["Create a fresh booking with a new ID.", "Report success based on the model’s last message."],
              "The remote operation may already have succeeded.", "Reconciliation avoids creating a second booking when the first response was lost."), end=4740)
lesson(4741, "operations", 4741, "Trace a slow model request", 12,
       "End-to-end latency includes queues, retrieval, model time and persistence. A trace connects the stages for one request.",
       choice("The API takes 12 seconds, the worker 0.8 seconds. What should you compare before changing models?",
              "The enqueue, worker-start and completion timestamps for the same request",
              ["The average output length last month", "A larger worker count without a baseline"],
              "Measure the gap before the worker started.", "The trace distinguishes queueing from other unmeasured stages."))
lab(4742, "6a", 4742, 4742, "Evaluate hybrid retrieval", "Compare lexical, dense and fused rankings on exact identifiers and paraphrases.",
    ["Record the held-out queries and relevant IDs.", "Calculate Recall@k and MRR.", "Explain a rank change after fusion."])
lab(4742, "6b", 4743, 4743, "Test a stateful tool agent", "Inspect the final environment after a valid and an invalid tool request.",
    ["Validate arguments before execution.", "Keep a trace of the attempts.", "Assert the final state and unwanted side effects."])
lab(4742, "6c", 4743, 4744, "Exercise an async gateway", "Send a repeat request and a burst, then distinguish a cache hit from a rate limit.",
    ["Show cache identity and isolation.", "Check the burst limit.", "Report a latency and the response status."])

lesson(5577, "pass-k", 5577, "Calculate pass@k", 15,
       "Sample k attempts without replacement from n completed runs. The chance of at least one success is one minus the chance of choosing only failures.",
       coding("Return the pass@k estimate for n attempts with c successes and 1 ≤ k ≤ n.",
              "from math import comb\n\ndef pass_at_k(n, c, k):\n    return 0.0\n",
              ["pass_at_k(5, 0, 2) == 0", "pass_at_k(5, 4, 2) == 1", "abs(pass_at_k(4, 1, 2) - 0.5) < 1e-9", "abs(pass_at_k(10, 3, 1) - 0.3) < 1e-9"],
              "Count all-failure subsets with comb(n - c, k).", "The ratio of all-failure subsets to all subsets is the probability of zero successes."), kind="Python")
lesson(5577, "judges", 5577, "Audit a model judge", 10,
       "A pairwise judge may favor the first answer even when the content is the same.",
       choice("Which experiment directly tests position bias?", "Score each pair twice, swapping the order.",
              ["Increase the length of response A.", "Remove all examples with ties."],
              "Change only the presentation order.", "A preference that flips with position indicates sensitivity to order."))
lesson(5577, "patching", 5577, "Interpret an activation patch", 10,
       "A controlled intervention replaces a chosen activation from a corrupted run with its counterpart from a clean run.",
       choice("What does a restored target score support?", "That the patched activation affects this behavior in the tested context.",
              ["That the model always uses one unique circuit.", "That the entire training set is known."],
              "Limit the conclusion to the intervention and examples.", "Control patches and more examples help test whether the effect generalizes."))
lab(5578, "7a", 5578, 5578, "Build a statistical evaluation suite", "Compare two systems on paired tasks with repeat trials.",
    ["Show uncertainty over tasks.", "Check pass@k on a known small example.", "Report judge agreement against reviewed labels."])
lab(5578, "7b", 5578, 5579, "Run a causal patching experiment", "Measure how replacing activations changes a target logit.",
    ["Record clean and corrupted baselines.", "Include a control intervention.", "Compare per-layer recovery."])
lesson(7109, "multimodal", 7109, "Connect images, audio and text", 12,
       "A multimodal system has to connect representations from different inputs. A contrastive objective rewards a matching image–text pair above mismatched pairs.",
       choice("In a correctly ordered batch of image–caption pairs, where do positive pairs sit in the similarity matrix?",
              "On the main diagonal", ["Only in the first row", "At all off-diagonal positions"],
              "Image i belongs to caption i.", "Each diagonal entry compares two items paired in the dataset."),
       coding("Given a square image-to-text score matrix, return the fraction of rows where the highest-scoring text matches the image. Break ties with the first index.",
              "import numpy as np\n\ndef recall_one(scores):\n    return 0.0\n",
              ["recall_one(np.eye(4)) == 1", "recall_one(np.array([[2., 1.], [4., 3.]])) == 0.5",
               "recall_one(np.zeros((4, 4))) == 0.25", "recall_one(np.array([[1, 2], [3, 0]])) == 0"],
              "Take argmax across each row and compare its index with the row number.",
              "Recall at one checks the highest-scoring match for each image. Reverse retrieval would use the other axis."), kind="Python")
lab(7109, "8a", 7109, 7110, "Fit a conditional flow", "Predict the velocity that moves a noisy point toward a data point.",
    ["Show how you sample time and interpolate.", "Report velocity loss.", "Compare guided and unguided samples."])
lab(7109, "8b", 7110, 7110, "Check a CLIP loss", "Build a symmetric image-to-text and text-to-image loss.",
    ["Normalize both embedding sets.", "Verify the uniform baseline against log(batch size).", "Compare matched and shuffled pairs."])
lesson(7531, "references", 7531, "Choose a mathematical reference", 10,
       "A good lookup starts by naming the mathematical object you need. The navigator ties specific chapters to common derivations.",
       choice("Which topic helps verify a constrained solution using complementarity?", "KKT conditions",
              ["Byte-pair encoding", "Word error rate"], "Look for the convex optimization reference.",
              "Complementary slackness connects inequality constraints with their nonnegative multipliers."),
       coding("Return the mean of a Beta posterior after observing successes and failures in independent Bernoulli trials.",
              "def posterior_mean(alpha, beta, successes, failures):\n    return 0.0\n",
              ["posterior_mean(1, 1, 0, 0) == 0.5", "posterior_mean(2, 3, 4, 1) == 0.6",
               "posterior_mean(1, 1, 0, 8) == 0.1"],
              "Update the two shape parameters with their respective counts before taking the mean.",
              "A Beta(a, b) distribution has mean a / (a + b). Each observation adds one to exactly one of its two counts."), kind="Python")

PATTERNS = [
    (10392, "LRU cache", "Evict the least recently used key when a new entry would exceed capacity.", "Refresh recency on both reads and writes."),
    (10392, "Sliding window maximum", "Produce one maximum for every complete window in a stream.", "Test duplicate maxima and expiry of an old maximum."),
    (10392, "Topological sort", "Order a dependency graph and detect cycles.", "Compare a diamond-shaped graph with a cycle."),
    (10392, "Prefix trie", "Return the longest cached prefix of a prompt.", "Handle a path that exists without an end marker."),
    (10393, "Merge retrieval lists", "Merge sorted lists with a heap and preserve ordering.", "Handle empty lists and tied values."),
    (10393, "Binary search on capacity", "Find the smallest feasible integer processing capacity.", "Show that the preceding capacity is infeasible."),
    (10393, "GPU reservations", "Merge overlapping reservation intervals.", "Define how touching endpoints behave and test nesting."),
    (10393, "Per-tenant rate limits", "Implement a sliding timestamp log for independent tenants.", "Test a burst exactly on the window boundary."),
    (10393, "Streaming median", "Maintain the median with two heaps.", "Check odd and even lengths after each insertion."),
    (10394, "Bounded async execution", "Limit concurrent work and retry temporary failures with a finite budget.", "Measure peak concurrency and prove permanent errors stop.")
]
PATTERN_TESTS = [
    coding("Implement get and put in constant time. A missing key returns −1. Reading a key makes it the most recent.",
           "from collections import OrderedDict\n\nclass LRUCache:\n    def __init__(self, capacity):\n        self.capacity = capacity\n\n    def get(self, key):\n        return -1\n\n    def put(self, key, value):\n        pass\n",
           ["c = LRUCache(2)\nc.put(1, 4)\nc.put(2, 7)\nc.get(1)\nc.put(3, 8)\n(c.get(1), c.get(2), c.get(3)) == (4, -1, 8)",
            "c = LRUCache(1)\nc.put(3, 4)\nc.put(3, 9)\nc.get(3) == 9", "LRUCache(2).get(1) == -1"],
           "Keep keys in access order. A hit and a write both move the key to the same end.",
           "The oldest key is the next eviction candidate. An overwrite changes recency without using another slot."),
    coding("Return the maximum in each length-k window, in linear time.",
           "from collections import deque\n\ndef sliding_window_max(nums, k):\n    return []\n",
           ["sliding_window_max([1, 3, -1, -3, 5, 3, 6, 7], 3) == [3, 3, 5, 5, 6, 7]",
            "sliding_window_max([3, 3, 1, 2], 2) == [3, 3, 2]", "sliding_window_max([-3, -9], 1) == [-3, -9]"],
           "Keep indices in a deque. Drop expired indices from the front and dominated candidates from the back.",
           "Each index enters once and leaves at most once. The front holds a maximum for the current window."),
    coding("Each edge (u, v) means u must run first. Order all n nodes from 0 to n−1. Return an empty list on a cycle.",
           "from collections import deque\n\ndef topo_sort(n, edges):\n    return []\n",
           ["topo_sort(4, [(0, 1), (0, 2), (1, 3), (2, 3)]) in ([0, 1, 2, 3], [0, 2, 1, 3])",
            "topo_sort(3, [(0, 1), (1, 0)]) == []", "sorted(topo_sort(3, [])) == [0, 1, 2]"],
           "Count incoming edges and start with all zero-count vertices. Count how many vertices you consume.",
           "A partial order that misses a cycle is an incomplete execution plan. Both orders for the independent branches are valid."),
    coding("Store strings. For a query return the longest complete stored word that is a prefix, or an empty string.",
           "class Trie:\n    def __init__(self):\n        self.root = {}\n\n    def insert(self, word):\n        pass\n\n    def longest_prefix(self, text):\n        return ''\n",
           ["t = Trie()\nt.insert('eval')\nt.insert('evals')\nt.longest_prefix('evalsuite') == 'evals'",
            "t = Trie()\nt.insert('eval')\nt.longest_prefix('eve') == ''",
            "t = Trie()\nt.insert('a')\nt.insert('abcd')\nt.longest_prefix('abx') == 'a'"],
           "Mark the ends of words. Track the most recent end marker as the query advances.",
           "The longest traversable path can extend past the last complete cached prefix."),
    coding("Merge descending lists of (score, document) pairs. Break score ties by input list order.",
           "import heapq\n\ndef merge_k_lists(lists):\n    return []\n",
           ["merge_k_lists([[], []]) == []",
            "merge_k_lists([[(5, 'x'), (1, 'z')], [], [(4, 'y')]]) == [(5, 'x'), (4, 'y'), (1, 'z')]",
            "merge_k_lists([[(2, 'z')], [(2, 'a')]]) == [(2, 'z'), (2, 'a')]"],
           "Push one head per nonempty list. Negate each score for a min-heap and include the list index.",
           "After a pop, only the winning list needs to contribute a new candidate."),
    coding("Process one batch per hour at most. A batch of size b costs ceil(b / speed) hours. Find the smallest positive speed that fits h hours.",
           "def min_batch_speed(batches, h):\n    return 1\n",
           ["min_batch_speed([3, 6, 7, 11], 8) == 4", "min_batch_speed([5, 10, 1], 3) == 10", "min_batch_speed([2, 2], 4) == 1"],
           "Search from 1 to the largest batch size. More speed never increases the required time.",
           "For the first input speed 4 takes 8 hours. Speed 3 takes 10, so 4 is minimal."),
    coding("Merge unsorted, closed intervals. Touching endpoints overlap. Return the merged intervals in increasing order.",
           "def merge_intervals(iv):\n    return iv\n",
           ["merge_intervals([[5, 7], [1, 3], [3, 6]]) == [[1, 7]]", "merge_intervals([[1, 5], [2, 3], [8, 9]]) == [[1, 5], [8, 9]]",
            "merge_intervals([[7, 8]]) == [[7, 8]]"],
           "Sort by start and compare each start with the latest merged end.",
           "Taking the maximum end preserves a containing interval when another interval is nested inside it."),
    coding("Implement allow(tenant, now). Count accepted requests in (now − window, now] independently per tenant. Times are nondecreasing.",
           "from collections import deque\n\nclass SlidingWindowRateLimiter:\n    def __init__(self, max_req, window_sec):\n        self.limit = max_req\n        self.window = window_sec\n\n    def allow(self, tenant, now):\n        return False\n",
           ["r = SlidingWindowRateLimiter(2, 10)\n[r.allow('a', t) for t in (0, 2, 3, 10, 11, 12)] == [True, True, False, True, False, True]",
            "r = SlidingWindowRateLimiter(1, 5)\n[r.allow(t, 1) for t in ('a', 'b', 'a')] == [True, True, False]"],
           "Discard expired timestamps before counting. A rejected request must leave the queue unchanged.",
           "An event exactly one window old has expired. The second case checks isolation between tenants."),
    coding("Maintain a running median with two heaps. Return the mean of the middle values for an even count.",
           "import heapq\n\nclass MedianTracker:\n    def __init__(self):\n        self.lo, self.hi = [], []\n\n    def add(self, x):\n        pass\n\n    def median(self):\n        return 0\n",
           ["m = MedianTracker()\n[m.add(x) for x in (10, 40, 20, 30)]\nm.median() == 25",
            "m = MedianTracker()\n[m.add(x) for x in (-4, 2, -4)]\nm.median() == -4",
            "m = MedianTracker()\nm.add(3)\na = m.median()\nm.add(6)\n(a, m.median()) == (3, 4.5)"],
           "Balance the heap sizes after each insertion. Negate values in the lower half to use a min-heap.",
           "The two roots expose the middle values. With one extra item on the lower side, its root alone is the median.")
]
for index, (page, title, goal, check) in enumerate(PATTERNS, 1):
    tests = PATTERN_TESTS[index-1:index]
    lesson(10392, f"pattern-{index}", page, title, 20, goal,
           *tests, written("Explain your solution and one additional test." if tests else "Save your async code or a link to the run and observed output.",
                   [check, "Explain the invariant.", "State time and space complexity."],
                   f"Find pattern {index} on the source page.", check), kind="Interview")

DRILLS = [
    (10395, "Causal attention", "Perturb a future token and show earlier outputs stay fixed."),
    (10395, "Custom backward pass", "Run a numerical gradient check for both inputs and weights."),
    (10395, "Byte-pair encoding", "Round-trip text containing Unicode and repeated byte pairs."),
    (10396, "Nucleus sampling and beam search", "Check probability mass after truncation and calculate a beam score by hand."),
    (10396, "K-means and logistic regression", "Test an empty cluster and check a regularized gradient."),
    (10397, "Grouped-query attention and RoPE", "Compare cached and full decoding. Use Lab 3A on page 2,362."),
    (10397, "Masked preference objectives", "Verify padding invariance with Lab 5B on page 3,406."),
    (10397, "Online softmax", "Compare tiled output with the dense result in Lab 4B on page 3,286.")
]
for index, (page, title, check) in enumerate(DRILLS, 1):
    lesson(10395, f"drill-{index}", page, title, 25, check,
           written("Record the implementation, inputs and result of a live coding run.",
                   ["Include the code or its location.", check, "Explain how you diagnosed an error."],
                   "Start with the smallest shape that exercises the behavior.", check),
           end=10396 if index == 3 else 10397 if index == 5 else page, kind="Interview")

DESIGNS = [
    ("Enterprise hybrid RAG", "Ten million documents, per-user access and p95 latency below 1.5 seconds."),
    ("Multi-tenant inference gateway", "A burst from one tenant must leave other tenants with predictable service."),
    ("Tool-using support agent", "An external action can succeed even when its reply times out."),
    ("Real-time ranking", "Select a short ranked list from ten million items in under 50 ms."),
    ("Multimodal triage", "Escalate uncertain decisions to a more expensive vision-language model.")
]
for index, (title, constraint) in enumerate(DESIGNS, 1):
    page = 10399 if index == 5 else 10398
    lesson(10398, f"design-{index}", page, title, 30, constraint,
           written("Sketch your design and explain one decision that you would revisit at 10× the load.",
                   ["Write a measurable service objective.", "Trace a request and a failure path.", "Estimate the bottleneck and propose a test."],
                   "Start with the data and the decision that each component owns.", "Compare your bottleneck and failure handling with the reference design."), kind="Design")

for index, (page, title) in enumerate([
    (10400, "Attention and optimization"), (10400, "Inference and model architecture"),
    (10400, "Learning and post-training"), (10401, "Retrieval and evaluation"), (10401, "Interpretability and generation")
]):
    start, stop = [(1, 6), (7, 12), (13, 18), (19, 22), (23, 25)][index]
    lesson(10400, f"questions-{index}", page, title, 20,
           f"Rehearse questions {start} through {stop} aloud. Keep the answer column covered until you have committed to an explanation.",
           written(f"Write and check your answers to questions {start}–{stop}.",
                   [f"I answered all {stop - start + 1} questions.", "I worked through a concrete example.", "I corrected any mismatches with the answer column."],
                   "For each answer give a mechanism, an assumption and a counterexample.",
                   "Use the printed answer key to compare the derivation, then revisit the weakest explanation."), kind="Interview")

lesson(10400, "critique", 10401, "Critique an AI paper", 15, "A paper’s claim is strongest when you can specify an experiment that could overturn it.",
       written("Choose one paper and defend or challenge its headline result.",
               ["Name the bottleneck and central claim.", "Check baseline budgets and ablations.", "Propose two experiments that distinguish the explanations."],
               "Consider whether the result survives a different batch size or sequence length.", "Check the five parts of the source critique."), kind="Interview")
for index, (title, output) in enumerate([
    ("Domain reasoning model", "Report held-out results, uncertainty and a reward curve."),
    ("Small language model", "Record a scaling or kernel benchmark against a reference."),
    ("Production retrieval agent", "Save retrieval results, grounded answers and a regression check."),
    ("Hybrid triage service", "Plot quality, cost and tail latency across routing thresholds.")
], 1):
    lesson(10400, f"capstone-{index}", 10401, title, 45, output,
           written("Save the project link, your contribution and a result you actually measured.",
                   ["Include reproducible inputs and a baseline.", output, "Explain one limitation and a next experiment."],
                   "Treat the guide’s example numbers as examples. Report your own measurements.",
                   "A portfolio result should be reproducible from the linked code and its evaluation inputs."), kind="Capstone")
lesson(10400, "star", 10401, "Rehearse a project story", 15,
       "A concrete project answer states the constraint, the action you personally took, the result and what you would test next.",
       written("Record a short answer about a technical trade-off, a failure or a research pivot.",
               ["Identify the situation and your responsibility.", "Explain your own decision.", "Use an observed result and one limitation."],
               "The assessment traffic change is one possible example. Explain why smoke tests missed it.",
               "A verified figure and a clear account of your contribution make follow-up questions easier."), end=10402, kind="Interview")

BOSSES = [
    ("Launch clearance", [
        choice("The lab passes one example. What would test your understanding before moving on?",
               "Predict a failure case and check it against the implementation.",
               ["Save the printed solution alone.", "Count how many pages you opened."],
               "An unexplored input can challenge your assumptions.", "A prediction followed by a check turns the example into a test.", 1),
        choice("A paper claims a new speed record. What belongs in the second pass?",
               "Inspect the axes, baselines and conditions of the timing plots.",
               ["Start by reimplementing the entire method.", "Only read the title."],
               "The middle pass checks supporting evidence.", "Reconstruction comes later. First verify what was measured.", 7),
        choice("Which activity belongs in the third pass?", "Reconstruct the work and uncover hidden assumptions.",
               ["Glance at the references.", "Collect paper titles."], "Try to reproduce the reasoning.",
               "Reconstruction is the deepest pass.", 7)]),
    ("Gradient check", [
        number("X has 6 features and the layer has 4 outputs. How many scalar entries does its weight gradient have?", 24,
               "Ignore the bias.", "The gradient and the weight matrix have shape 6 × 4.", 9),
        choice("Cross-validation looks excellent after imputing from the entire dataset. What should change?",
               "Fit the imputer on each training fold.", ["Use all the validation labels.", "Fit it after merging test and training rows."],
               "Look for a statistic shared across the split.", "The validation distribution must not influence fitted preprocessing.", 15)]),
    ("Training stability", [
        number("With He initialization and fan-in 50, what variance should the weights have?", .04,
               "Use 2 divided by fan-in.", "2 / 50 = 0.04.", 622),
        choice("Which layer depends on running statistics in its usual evaluation mode?", "BatchNorm",
               ["LayerNorm", "RMSNorm"], "Find the layer that uses batch statistics during training.",
               "BatchNorm typically uses accumulated statistics at inference.", 624)]),
    ("Decoder budget", [
        number("4 layers, 8 tokens, 2 KV heads, width 16, FP16. How many total KV cache bytes?", 4096,
               "Include both keys and values.", "4 × 8 × 2 × 16 × 2 × 2 = 4,096.", 2360),
        choice("Which change can reduce stored KV heads while keeping more query heads?", "Grouped-query attention",
               ["A wider feed-forward layer", "A new tokenizer"], "Share each key and value head.", "Queries can share keys and values.", 2360)]),
    ("Throughput limit", [
        number("Compute peaks at 90 TFLOP/s. Bandwidth is 1 TB/s. At intensity 24 FLOPs/byte, what throughput ceiling applies in TFLOP/s?",
               24, "Use the smaller bound.", "The bandwidth ceiling is 24 TFLOP/s.", 3282),
        choice("What allows exact softmax across blocks?", "A running maximum and a rescaled exponential sum",
               ["A separate final softmax per block", "Dropping old keys"], "Every block needs the same final denominator.",
               "Rescaling lets a later maximum update earlier contributions.", 3282)]),
    ("Reward signal", [
        number("A terminal move earns −1. The usual discount is 0.9. What is the terminal target?", -1,
               "Terminal states have no future reward.", "Only the immediate reward remains.", 3403),
        choice("Which comparison supplies a preference example?", "Chosen versus rejected responses for the same input",
               ["A prompt versus its length", "Two runs on different tasks"], "Hold the prompt fixed.", "Pairing controls for the question being answered.", 3404)]),
    ("Retrieval incident", [
        choice("A customer sees restricted snippets. Where should access restrictions first apply?", "During candidate retrieval",
               ["After generating an answer", "Only in the final renderer"], "Constrain which documents can be considered.", "Filter access before candidates enter the prompt.", 4739),
        number("A query’s first relevant result is ranked fourth. What is its reciprocal rank?", .25,
               "Take one divided by rank.", "1 / 4 = 0.25.", 4742)]),
    ("Evaluation review", [
        number("Exactly 2 of 4 samples pass. What is pass@2, rounded to 3 decimal places?", .833,
               "One of six possible pairs contains only failures.", "1 − 1/6 = 0.833 to three decimal places.", 5577),
        choice("Two models were tested on the same prompts. Which bootstrap respects the pairing?", "Resample prompt IDs and retain both scores.",
               ["Resample the model scores independently.", "Resample just the winning examples."],
               "Keep the comparison within a prompt intact.", "Matched scores preserve within-prompt dependence.", 5577)]),
    ("Cross-modal match", [
        number("A batch has 8 unique image-caption pairs. How many off-diagonal similarities are in its square matrix?", 56,
               "Count all entries and subtract the paired ones.", "64 − 8 = 56.", 7110),
        choice("What makes the CLIP loss symmetric?", "Combining image-to-text and text-to-image prediction",
               ["Reversing the images", "Duplicating each caption"], "Transpose the logits.", "Both retrieval directions contribute.", 7110)]),
    ("Proof checkpoint", [
        number("A fair binary outcome has entropy of how many bits?", 1, "Use base-two logarithms.", "Each equiprobable outcome costs one bit.", 7531),
        choice("For an inactive inequality at a KKT point, what must its multiplier be?", "Zero",
               ["Exactly one", "Strictly negative"], "Use complementary slackness.", "A strictly slack constraint must have zero multiplier.", 7531)]),
    ("Final interview", [
        choice("A model got faster. Which comparison best isolates the reason?", "Hold workload and hardware constant and vary the claimed change.",
               ["Compare two unrelated systems.", "Select only the fastest run."], "Ablate one variable.",
               "A matched experiment isolates the improvement.", 10401),
        written("Give a one-minute project answer with a number you can defend.",
                ["State the constraint.", "Describe what you personally changed.", "Give evidence, a trade-off and a follow-up test."],
                "Choose a concrete project you could discuss without notes.", "Compare your answer with the leadership prompts and keep the actual measurements.", 10402)])
]
