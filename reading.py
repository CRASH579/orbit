"""Source-grounded activities for the books and research papers."""

from collections import Counter
from random import Random
import re

from practice import ACTIVITIES, BOSSES, choice, written


PAPERS = {
    6: "Read a paper in three passes with increasing depth.",
    2155: "Use local receptive fields and shared weights to recognize handwritten documents.",
    2201: "Train a deep convolutional image classifier with GPUs, ReLU and regularization.",
    2210: "Predict surrounding words or a target word to learn compact word vectors.",
    2222: "Adapt each gradient update using bias-corrected first and second moment estimates.",
    2237: "Randomly omit units during training to reduce co-adaptation.",
    2267: "Normalize activations with minibatch statistics during training.",
    2278: "Normalize across a layer’s features for each example independently.",
    2292: "Learn residual functions relative to shortcut connections.",
    2304: "Train a latent-variable model using a variational bound and reparameterized samples.",
    2318: "Train a generator against a discriminator in a two-player objective.",
    2327: "Use an encoder and a decoder to map variable-length sequences.",
    2336: "Learn a soft alignment over source states for each translation step.",
    2351: "Learn action values from pixels using replayed transitions in Atari games.",
    2365: "Build a sequence transducer around attention without recurrent or convolutional layers.",
    2380: "Combine generative language-model pretraining with supervised task adaptation.",
    2392: "Pretrain bidirectional representations by predicting masked tokens.",
    2408: "Express different NLP problems as text-to-text tasks under one transfer framework.",
    2475: "Study zero-shot task behavior that emerges from language modeling on web text.",
    2499: "Evaluate how language models use examples in context without gradient updates.",
    2574: "Rotate query and key pairs to encode relative position in their dot product.",
    2588: "Share key and value projections among groups of query heads.",
    2595: "Fit empirical power laws linking language-model loss to model size, data and compute.",
    2625: "Rebalance model parameters and training tokens under a fixed compute budget.",
    2661: "Study how filtering and deduplication shape a large cleaned web corpus.",
    2699: "Compare language-model data recipes under controlled training and evaluation budgets.",
    2788: "Train a small code model using high-quality textbook-style examples.",
    2814: "Transfer a teacher’s behavior with softened class probabilities.",
    2823: "Route each token to a single expert to scale sparse model capacity.",
    2863: "Use a sparse mixture of eight experts with two selected per token.",
    2876: "Specialize experts through fine-grained segmentation and shared experts.",
    2909: "Use input-dependent state-space parameters and a hardware-aware scan.",
    2945: "Train open foundation models on large amounts of publicly available data.",
    2972: "Document the data, scaling, post-training and evaluations of the Llama 3 family.",
    3064: "Combine latent attention, sparse routing and mixed-precision training at scale.",
    3117: "Release data, training code and intermediate artifacts to enable open language-model research.",
    3138: "Organize the development, capabilities, adaptation and evaluation of large language models.",
    3288: "Tile exact attention to reduce traffic between accelerator memory levels.",
    3322: "Manage attention keys and values in blocks to reduce serving fragmentation.",
    3338: "Verify several tokens from a fast draft model while preserving the target distribution.",
    3351: "Learn small low-rank weight updates while freezing the original weights.",
    3377: "Backpropagate into adapters through a frozen four-bit base model.",
    4198: "Learn a reward model from human comparisons of trajectory segments.",
    4215: "Limit policy changes using a clipped probability-ratio objective.",
    4227: "Combine supervised demonstrations, human rankings and reinforcement learning to follow instructions.",
    4295: "Use written principles for critique, revision and AI feedback.",
    4329: "Measure the gap between optimizing a proxy reward and the intended reward.",
    4357: "Optimize preferences directly from chosen and rejected responses relative to a reference policy.",
    4384: "Bootstrap reasoning by generating rationales and training on successful solutions.",
    4414: "Explore mathematical reasoning training and group-relative policy optimization.",
    4444: "Compare supervision of intermediate reasoning steps with supervision of final answers.",
    4473: "Investigate how reinforcement learning and cold-start examples affect learned reasoning.",
    4559: "Document a reproducible post-training recipe including verifiable rewards.",
    4641: "Allocate test-time computation according to problem difficulty.",
    4678: "Elicit intermediate reasoning by including worked demonstrations in prompts.",
    4721: "Measure how changing the position of relevant information affects long-context performance.",
    5280: "Use siamese encoders to produce sentence vectors for similarity search.",
    5291: "Train separate question and passage encoders for open-domain question answering.",
    5304: "Condition generation on passages selected from an external retrieval index.",
    5323: "Train general text embeddings with contrastive learning on weakly supervised pairs.",
    5340: "Learn nested representations that remain useful when truncated to different lengths.",
    5375: "Compare token-level representations with late interaction for passage ranking.",
    5385: "Compare text embedding models across diverse tasks and datasets.",
    5409: "Interleave reasoning with actions and observations from an environment.",
    5442: "Teach a model when to insert API calls using a self-supervised signal.",
    5459: "Study how the interface between a coding agent and its tools changes task performance.",
    6210: "Quantify uncertainty in benchmark scores and paired system differences.",
    6224: "Identify evaluation choices that affect reproducibility and model comparisons.",
    6255: "Measure performance across many academic and professional subject areas.",
    6282: "Evaluate models across scenarios using multiple metrics under a common protocol.",
    6444: "Construct challenging graduate-level questions validated by domain experts.",
    6472: "Use real repository issues and tests to evaluate whether a model can repair software.",
    6524: "Study agreement between model judges and human preferences in multi-turn chat.",
    6553: "Measure how response position affects a language-model evaluator’s preference.",
    6564: "Collect blind pairwise human votes to compare conversational systems.",
    6593: "Test for benchmark exposure using likelihood differences under reordered examples.",
    6611: "Develop a challenging cross-disciplinary benchmark of expert questions.",
    6640: "Test general assistants on tasks requiring reasoning, tools and information access.",
    6664: "Evaluate tool use with simulated users, domain policies and verifiable end states.",
    6714: "Evaluate computer-use agents on tasks in real desktop environments.",
    6765: "Relate agent success probability to the time people require for comparable tasks.",
    6810: "Describe practical safety challenges such as side effects and reward misspecification.",
    6839: "Investigate how sparse features can share fewer representation dimensions.",
    6901: "Study whether undesirable learned behavior persists through later safety training.",
    6972: "Study differences between model behavior in different perceived training contexts.",
    7111: "Process a sequence of image patches using a transformer encoder.",
    7133: "Contrast matching and mismatching image–text pairs to support zero-shot transfer.",
    7181: "Condition a language model on interleaved visual inputs with gated cross-attention.",
    7235: "Use instruction-following data to connect a visual encoder with a language model.",
    7260: "Pretrain speech representations by predicting masked latent audio units contrastively.",
    7279: "Train speech recognition from large quantities of weakly supervised audio and text.",
    7307: "Combine convolutions and self-attention for local and global speech patterns.",
    7312: "Evaluate multilingual translation across scheduled Indian languages.",
    7407: "Learn a reverse process to denoise progressively corrupted data.",
    7432: "Move diffusion into a compressed latent representation to reduce image synthesis cost.",
    7477: "Train a vector field by regressing velocities along probability paths.",
    7505: "Connect vision-language pretraining to robotic actions represented as tokens."
}

# One teaching note per printed chapter, in the order of this edition.
CHAPTERS = {
    16: (
        "A model can fit every training point and still miss the pattern. Compare its errors on the examples it saw and on fresh ones.",
        "A batch lets a processor apply one operation to many examples. Track the batch dimension separately from the features of one example.",
        "A loss scores the current prediction. Its gradient tells the optimizer how a small parameter change would affect that score.",
        "A layer has a contract. Write the input shape, the operation and the resulting output shape before counting parameters.",
        "An architecture controls which inputs can interact and which computations share parameters. Follow one output back to its inputs.",
        "The required prediction determines the output structure. A class per image and a class per pixel call for different targets.",
        "A generative model learns how plausible examples are distributed. Drawing two samples under the same condition exposes what remains uncertain.",
        "A larger training budget can change which approach wins. Compare quality at the same cost before attributing an improvement to architecture.",
    ),
    205: (
        "The same data can be viewed as vectors, observations from a distribution or inputs to a loss. Each view answers a different question.",
        "The columns of a matrix show where it sends the basis vectors. A linear combination of columns gives the image of any input vector.",
        "An inner product defines lengths and angles. Projection picks the component of a vector along a direction.",
        "A factorization rewrites one transformation as simpler ones. In an SVD, the singular values tell you which directions get stretched most.",
        "A derivative approximates a small change locally. For a vector output the Jacobian maps input perturbations to output perturbations.",
        "Marginalization removes a variable by adding up its possible contributions. Conditioning fixes an observation and renormalizes what remains.",
        "The negative gradient gives a local descent direction in Euclidean space. The step size determines whether a finite move actually helps.",
        "Fitting, selecting and testing a model use data for different decisions. Repeatedly tuning to test results makes that estimate optimistic.",
        "Least squares projects the target vector onto the span of the design columns. At the optimum, the residual is orthogonal to those columns.",
        "PCA finds orthogonal directions of large variance in centered data. Keeping fewer directions trades reconstruction accuracy for compression.",
        "A mixture assigns each example a probability of belonging to each component. Those probabilities act as weights when refitting the components.",
        "A support vector machine seeks a wide margin. Examples on or inside that margin can influence the fitted boundary directly.",
    ),
    626: (
        "A differentiable model connects a prediction to a scalar loss. Following the same computation backward gives a learning signal.",
        "Shapes constrain which operations make sense. Check the dimensions before differentiating a matrix expression.",
        "A dataset defines which examples count. A loss defines which errors matter and how strongly each one contributes.",
        "A linear score combines features with a weighted sum. Each weight gives the change in score per unit change in that feature.",
        "Stacking affine maps alone gives another affine map. Nonlinear activations let a network represent more complex functions.",
        "Reverse-mode differentiation propagates sensitivities from the output. When a value feeds two paths, their gradient contributions add.",
        "A convolution reuses a kernel at many locations. The receptive field tells you which part of the input can influence one output.",
        "Convolution needs a meaningful neighborhood. In a time series the neighborhood is a time window, and future samples may be unavailable.",
        "Increasing depth changes the path a gradient must travel. A residual connection adds a shorter path for both information and gradients.",
        "Attention updates a token using a weighted combination of values. Query and key similarities control how that weight is shared.",
        "A mask controls which positions can exchange information. For next-token prediction, access to future tokens would leak the answer.",
        "Message passing updates a node from its neighbors. Repeating it lets more distant nodes influence the result.",
        "A recurrent model reuses one update rule over time. Its hidden state carries a summary of earlier inputs.",
    ),
    1004: (
        "Learning changes parameters using examples. Generalization is the ability to make useful predictions on fresh samples.",
        "Tensor shape, data type and broadcasting determine what a line of numerical code computes. A tiny array makes implicit expansion visible.",
        "Linear regression outputs a continuous value. Squared loss gives larger residuals more influence over the update.",
        "Softmax converts relative class scores into probabilities. Adding the same constant to every score leaves those probabilities unchanged.",
        "Hidden layers learn intermediate features. Training error and validation error together help distinguish lack of fit from overfitting.",
        "A model combines parameters, state and a forward computation. Saving weights alone may omit state needed to resume training exactly.",
        "A small kernel shares parameters across spatial locations. Stride and padding determine which locations appear in the output.",
        "CNN designs differ in how they widen, deepen and reconnect layers. Compare the shortest path across each block.",
        "A recurrent state is updated one position at a time. Backpropagation through time follows the dependencies created by those updates.",
        "A gate controls how much previous state survives and how much new information enters. Inspect what happens at both extremes.",
        "Attention scores become weights along the key axis. A causal mask removes future keys before normalization.",
        "An optimizer converts noisy gradients into steps. Momentum averages directions over time, while adaptive methods also rescale coordinates.",
        "Throughput depends on the slowest stage of the workload. Separate input preparation, transfer and computation when measuring a run.",
        "Classification predicts a label, detection localizes objects and segmentation labels pixels. The annotations and evaluation metrics change with the task.",
        "A pretraining objective creates targets from text. The context exposed during that task determines what the representation can exploit.",
        "A downstream language task pairs a representation with a prediction rule. Decide which tokens need predictions and which provide context.",
        "An action can change both the reward now and the states visited later. A value estimate accounts for those future consequences.",
        "A Gaussian process defines a joint distribution over function values. Kernel covariances determine how one observation changes nearby predictions.",
        "Hyperparameter search uses validation performance to allocate trials. Keep an independent test set for the final estimate.",
        "A generator produces candidates and a discriminator learns to distinguish their source. Each model changes the other model’s training signal.",
        "Recommendations depend on what the user had a chance to see. An unobserved interaction can mean a lack of exposure.",
    ),
    3407: (
        "Reinforcement learning uses experience to improve decisions. A reward observed now can reflect an action taken much earlier.",
        "A bandit balances gathering information against choosing the best option so far. Trying an uncertain arm changes what you can learn.",
        "A Markov state retains the information needed to predict the next transition given the action. A policy specifies how actions are selected.",
        "With a transition model, a Bellman backup averages over possible next states. Policy evaluation and improvement can then alternate.",
        "Monte Carlo prediction averages returns from completed episodes. It needs no estimate of the value at the next state.",
        "A temporal-difference error compares the current estimate with a reward plus a discounted next estimate. Learning can begin before the episode ends.",
        "An n-step return uses several observed rewards before bootstrapping from a value estimate. Changing n moves the boundary between the two.",
        "Planning updates value estimates from simulated experience. The learned model determines which errors those imagined transitions can introduce.",
        "A value approximator shares parameters across states. Updating the prediction for one state can change predictions elsewhere.",
        "An approximate action value can guide both the next action and the learning update. Track how exploration changes the data being fitted.",
        "Off-policy learning evaluates a policy using experience from another. Bootstrapping and approximation can make this combination unstable.",
        "An eligibility trace records which past features should receive credit from the current prediction error. Its decay sets the memory length.",
        "A policy gradient changes action probabilities using sampled outcomes. An action-independent baseline can reduce variance while preserving the expected gradient.",
        "A learning rule can be tested by asking which behavioral observations it predicts. Separate the measured response from a proposed internal mechanism.",
        "Reward prediction errors describe a difference between expectation and outcome. The timing of a measured response helps test that explanation.",
        "An applied RL problem depends on the chosen state, actions and reward. A change to any of those can change the policy learned.",
        "A simplified environment leaves out part of the real decision problem. Identify which assumption matters when transferring the method.",
    ),
    3955: (
        "Human feedback supplies a training signal about what people prefer. The choice of evaluator and comparison changes what that signal means.",
        "Ranking two outputs can be easier than specifying an exact numerical reward. That observation links early preference learning to language model training.",
        "A training pipeline produces several distinct artifacts. Track which model generates samples, which one scores them and which parameters change.",
        "Supervised fine-tuning increases the likelihood of demonstration answers. Demonstrations convey desired behavior through the examples selected.",
        "A reward model can learn from score differences between paired outputs. A good ranking on familiar pairs may break on new policy outputs.",
        "Policy optimization makes highly rewarded outputs more likely. Controlling divergence from a reference can restrain how far the policy moves.",
        "Extra inference time can fund longer reasoning or more candidate solutions. Compare methods at the same token budget and with the same verifier.",
        "Direct preference methods update a policy from chosen and rejected examples. The relative likelihood of the responses is central to the objective.",
        "Rejection sampling filters generated candidates before training. A stronger filter can improve average quality while reducing diversity.",
        "Preferences depend on context and on who is judging. Disagreement can reveal real differences in priorities.",
        "A preference dataset reflects the prompts, candidates, rubric and raters used to collect it. Each choice affects the learned ranking.",
        "A student model can learn from a teacher’s generated examples. Coverage gaps or systematic teacher errors may carry over to the student.",
        "A tool call separates deciding what operation to request from executing it. Check the selected operation, arguments and use of the result separately.",
        "As optimization pressure increases, a policy may exploit a weakness in its reward model. Compare proxy scores against independent judgments.",
        "Regularization adds a cost to some policy changes. The strength of that cost influences how much the policy can adapt.",
        "An evaluation measures behavior under a particular prompt distribution and judging procedure. Varying either can change the ranking.",
        "A product requirement becomes testable when it describes observable responses in concrete situations. Include cases where two requirements conflict.",
    ),
    4745: (
        "An AI application combines a model with data and product logic. Start with an observable user outcome and trace which component can change it.",
        "Training data, tokenization and the learning objective shape what a model can predict. Sampling controls how predictions become a response.",
        "An evaluation set estimates behavior on a target population. Its coverage determines which failures the estimate can reveal.",
        "A system can fail even if its model answers correctly in isolation. Score the whole workflow, then use component tests to locate the fault.",
        "A prompt supplies instructions, context and examples. Change one element at a time on a fixed set of inputs to measure its effect.",
        "Retrieval selects evidence and generation turns that evidence into an answer. Check whether the needed passage was found before judging how it was used.",
        "Fine-tuning changes model parameters using training examples. Measure gains on unseen inputs and check whether earlier capabilities have regressed.",
        "Data quality depends on the intended behavior. A duplicate across training and evaluation can make memorization look like generalization.",
        "Time to first token and time per output token measure different work. Batching can increase throughput while an individual request waits longer.",
        "Feedback describes the experience a user had with one version of a system. Keep the inputs and version together to make failures reproducible.",
    ),
    5580: (
        "Risk estimates depend on both likelihood and consequence. Separate the evidence for each step in a proposed chain of events.",
        "A learning objective rewards measurable behavior on training data. Deployment can expose situations that data did not represent.",
        "An agent may satisfy a proxy objective while missing the intended result. Look for a simple example where the two scores disagree.",
        "A system-level requirement needs evidence across normal and unusual conditions. Record the assumptions that limit each piece of evidence.",
        "Interactions between individually sound components can produce unexpected outcomes. Follow feedback loops and delays across the system.",
        "Different ethical commitments can recommend different choices in the same case. Identify whose interests count and which assumptions matter.",
        "A decision that benefits one participant may impose costs on others. Compare individual incentives with the outcome when everyone acts similarly.",
        "Governance assigns responsibility for decisions. Identify who has the information to judge an outcome and who can act on it.",
        "A utility function represents a preference ordering under stated assumptions. Changing the scale can affect comparisons of uncertain outcomes.",
        "Ethical theories differ in which features of a decision carry weight. Test a principle on two cases differing in a single consequence or obligation.",
    ),
    7532: (
        "Communication can be made reliable by adding structured redundancy. The rate measures how many useful bits travel per channel use.",
        "Surprise increases as an observation becomes less likely. Entropy is the average surprise under the distribution that generates observations.",
        "Bayesian inference combines prior beliefs with the likelihood of the observations. Compare hypotheses using their relative posterior weights.",
        "Long messages from a regular source concentrate on a typical set. Its size explains the link between entropy and achievable compression.",
        "A prefix code lets the decoder know when a symbol ends. Reserving short codewords for likely symbols can reduce the average length.",
        "A stream code assigns bits to a sequence. Sharing the bit budget across symbols can reduce rounding overhead.",
        "An integer code must let the decoder determine where each integer ends. The assumed frequency of large integers influences which code is efficient.",
        "Dependence can make one observation informative about another. Mutual information measures the expected reduction in uncertainty.",
        "A noisy channel assigns a distribution of outputs to each input. Inference runs that relationship backward using the input probabilities.",
        "Capacity is the highest rate approached with arbitrarily low error under the channel assumptions. Coding over longer blocks can improve reliability.",
        "A code spreads valid messages apart so a noisy observation can still identify a likely original. The appropriate distance depends on the channel.",
        "A hash assigns items to a smaller address space. Collisions impose a trade-off between memory, lookup cost and how many candidates need checking.",
        "A binary linear code can be described by parity constraints. A nonzero syndrome signals that a received word violates at least one constraint.",
        "A random ensemble argument can establish the existence of good codes even when constructing an efficient decoder is a separate problem.",
        "Check a proposed coding result by counting possible inputs and outputs. A limiting case often exposes a missing factor or a mistaken unit.",
        "A message summarizes what part of a graph implies about a shared variable. On a tree, carefully ordered local updates yield exact marginals.",
        "A noiseless channel can still restrict which symbol sequences are allowed. Count legal sequences as length grows to infer the attainable rate.",
        "Each crossing in a word puzzle constrains two possible answers. Propagating local constraints can reduce the search over complete assignments.",
        "Information about an environment can change the growth of a population. The relevant average depends on how outcomes compound over generations.",
        "Clustering introduces an unobserved group label. Inference can express uncertainty about membership instead of forcing an early assignment.",
        "Enumeration scores every possible latent assignment. Summing those scores provides an exact reference for a small problem.",
        "With unknown cluster labels, a likelihood sums over possible memberships. Alternating between soft assignments and parameter updates can improve it.",
        "A distribution specifies both its support and how probability is allocated. Verify normalization and inspect what each parameter changes.",
        "Marginalization adds up the contributions of hidden variables. A good elimination order reuses shared factors and avoids repeated work.",
        "In a trellis, many paths share the same intermediate state. Forward and backward messages summarize all those paths at each position.",
        "Graph structure determines which factors must be combined when a variable is removed. Large intermediate factors drive the cost of exact inference.",
        "Laplace’s method approximates a log density near a mode by a quadratic. Its curvature determines the spread of the local Gaussian approximation.",
        "Model evidence averages likelihood over a prior. A model that fits well only in a tiny parameter region can have low evidence.",
        "Monte Carlo estimation replaces an expectation with an average over samples. Sampling variation remains even when the target distribution is correct.",
        "Correlated samples contain less information than the same number of independent draws. Measure mixing as well as iteration speed.",
        "An Ising model couples neighboring binary variables. Small changes to local preferences can produce large changes in collective behavior.",
        "Coupling chains using shared randomness can remove dependence on the initial state. Exact sampling requires showing that all relevant paths coalesce.",
        "Variational inference turns a difficult probability calculation into optimization over a simpler family. The chosen family limits which dependencies survive.",
        "Independent component analysis seeks latent sources whose joint density factors. Scale and ordering can remain ambiguous even after separation.",
        "An inference problem becomes easier to inspect once you distinguish observed variables, unknown quantities and assumptions about their relationship.",
        "Decision theory combines uncertainty with the cost of being wrong. The most probable outcome need not imply the best action.",
        "A posterior conditions on observed data. A sampling distribution describes variation over hypothetical repetitions of an experiment.",
        "A network composes simple transformations. Intermediate representations let a later unit make distinctions unavailable from a single linear score.",
        "A threshold on a weighted sum divides feature space with a hyperplane. A nonseparable labeling cannot be fitted by that rule alone.",
        "Capacity can be studied by counting the labelings a classifier can realize. The positions of the examples matter as well as their number.",
        "Learning as inference treats weights as uncertain. Predictive probabilities can average over several plausible parameter settings.",
        "A Hopfield network stores patterns as attractors. Starting from a partial pattern can lead to a stored state through local updates.",
        "A Boltzmann machine assigns probabilities using an energy function. Hidden states contribute to the probability of each visible configuration.",
        "Backpropagation applies the chain rule through multiple layers. A weight shared across examples accumulates contributions from each use.",
        "A Gaussian process places a distribution on functions. The covariance function specifies which inputs should have related outputs.",
        "Deconvolution tries to infer a signal after blurring. Frequencies strongly suppressed by the blur are especially sensitive to noise.",
        "Sparse parity checks connect bits to local constraints. Iterative decoding passes reliability information along this sparse graph.",
        "A convolutional code carries memory through states. Turbo decoding exchanges soft estimates between component decoders.",
        "Repeating bits introduces redundancy. Interleaving and accumulation redistribute the effect of those bits across the transmitted sequence.",
        "A fountain code produces an ongoing stream of encoded symbols. A receiver can reconstruct the data after collecting enough useful combinations.",
    ),
    8172: (
        "Convexity gives a local optimum a global meaning. The challenge is recognizing when an objective and its constraints have the necessary structure.",
        "A set is convex when it contains the line segment between any two of its points. Intersections preserve that property.",
        "Along a segment, a convex function lies below the chord joining its endpoint values. A differentiable convex function lies above its tangent planes.",
        "A convex minimization problem has a convex objective and a convex feasible region. An equivalent reformulation may make those properties visible.",
        "The dual problem supplies a lower bound for a minimization problem. When feasible primal and dual values agree, they certify optimality.",
        "A norm specifies which residual patterns are costly. Squared error emphasizes large residuals, while absolute error grows linearly.",
        "An estimator is an optimization problem once its criterion and constraints are specified. Taking a negative log often converts products into sums.",
        "Distances, separating planes and enclosing shapes can often be expressed with convex constraints. Draw the feasible region in two dimensions first.",
        "A search direction and a step length play different roles. Newton’s method uses local curvature to choose a direction.",
        "An equality constraint restricts feasible directions. The Lagrange multiplier captures how the objective responds to a change in the constraint.",
        "A barrier grows near a constraint boundary. Reducing its relative weight moves the solution toward the constrained optimum.",
    ),
    8886: (
        "A probabilistic model describes uncertainty about observations and hidden quantities. A prediction can retain that uncertainty as a distribution.",
        "A one-dimensional distribution assigns probability to outcomes or intervals. Compare its support, location and spread before choosing a family.",
        "A joint distribution describes variables together. Conditional distributions expose how observing one variable changes predictions about another.",
        "An estimator is a function of a random sample. Bias and variance describe different sources of error over repeated samples.",
        "An action minimizes expected loss under the predictive distribution. Unequal mistake costs can shift the optimal classification threshold.",
        "Cross-entropy measures expected coding cost under a proposed distribution. Its excess over entropy is the KL divergence from the true distribution.",
        "Matrix operations can be interpreted as changes of coordinates and projections. Singular values reveal how strongly a linear map stretches different directions.",
        "Optimization uses the local geometry of an objective to choose an update. Uneven curvature across directions can make one learning rate inefficient.",
        "Linear discriminant analysis models class-conditional Gaussians with shared covariance. The shared quadratic terms cancel when comparing two classes.",
        "Logistic regression models log odds as a linear function. A fixed change in log odds has a different probability effect near the extremes.",
        "A regression coefficient describes a change in the fitted mean with other features held fixed. Strongly correlated features can make individual estimates unstable.",
        "A generalized linear model relates a linear predictor to a response mean through a link function. The observation family constrains the range and variance.",
        "Tabular features may use very different scales and encodings. How inputs are normalized and represented changes the first layer’s learning problem.",
        "Image networks exploit spatial structure. Track the receptive field to see when information from distant pixels can first interact.",
        "Sequence models encode dependencies across positions. Which positions may be used depends on whether the task requires causal prediction.",
        "An exemplar-based prediction uses similarity to stored examples. Rescaling a feature can change which examples count as neighbors.",
        "A kernel evaluates an inner product in a feature space. The kernel choice determines which similarities can influence predictions.",
        "A decision tree partitions the input space. Averaging many diverse trees reduces variance, while boosting fits successive corrections.",
        "Learning from few labels requires an extra assumption about useful structure or transferable features. Check how the method behaves when that assumption fails.",
        "A lower-dimensional representation preserves selected relationships and loses others. The objective determines what counts as a good reconstruction.",
        "A clustering depends on a similarity measure or a generative model. Inspect points near a boundary to see how membership is assigned.",
        "A user–item matrix usually contains many missing entries. Shared latent factors allow observed interactions to inform predictions for unseen pairs.",
        "A graph embedding turns nodes or relations into vectors. The training objective determines which neighborhoods become close in that space.",
    ),
    9746: (
        "A language task begins with a choice of unit and context. The same expression can have different interpretations in different situations.",
        "Tokenization determines which pieces of text a model can reuse. A smaller vocabulary often needs more tokens to represent the same input.",
        "An n-gram model estimates the next token from a fixed window. Smoothing reserves probability for events missing from the observed counts.",
        "Logistic regression turns weighted language features into a class probability. A learned coefficient changes log odds when its feature is present.",
        "Embeddings represent words as vectors. Similar contexts contribute to similar representations under distributional training.",
        "A neural language model learns intermediate features while predicting tokens. The objective specifies which prediction errors update the embeddings.",
        "A transformer combines information across positions through attention. The prediction mask determines what each position can see.",
        "Post-training changes how a pretrained model responds to requests. Demonstrations and preference comparisons provide different training signals.",
        "A masked language model predicts hidden tokens using surrounding context. The same token can receive different representations in different sentences.",
        "A correlation between a feature and a prediction suggests a hypothesis. Intervening on the feature tests whether the prediction depends on it.",
        "A retrieval system ranks passages for a query. Evaluate the evidence retrieved separately from the answer produced using it.",
        None,  # This edition provides only the Agents chapter title.
        "Translation has several valid outputs for the same sentence. A decoder searches among candidate sequences using context from the source.",
        "A recurrent network carries information forward in its state. An LSTM learns gates that control which parts of its memory to retain.",
        "A speech waveform varies over time. Short analysis windows reveal which frequencies contribute to a particular sound.",
        "Speech recognition maps many acoustic frames to a shorter token sequence. Alignment accounts for uncertainty about when each token was spoken.",
        "Speech synthesis must choose a pronunciation and timing before producing a waveform. The same text permits several natural intonation patterns.",
        "Sequence labeling predicts a category for each token. Neighboring labels can constrain which spans form a valid entity.",
        "A constituency tree groups words into nested phrases. A grammar can license multiple trees for the same sentence.",
        "A dependency tree connects words through directed head–dependent relations. The attachment of one phrase can change the sentence’s interpretation.",
        "Information extraction turns text into structured claims. A relation needs the right participants, and an event may also require a time and place.",
        "Semantic roles describe who did what to whom. An active and a passive sentence can express the same roles using different syntax.",
        "A sentiment lexicon assigns scores to expressions. Negation and context can change how those scores combine in a sentence.",
        "Coreference groups mentions referring to the same entity. Entity linking associates a mention with a record in a knowledge base.",
        "Discourse coherence depends on connections between statements. Compare how a causal link and a contrast change the interpretation of the same pair.",
        "A dialogue turn depends on shared context and the current goal. A clarification can resolve ambiguity before the next action is chosen.",
    ),
}


WORD = re.compile(r"[A-Za-z][a-zA-Z-]{4,}\b")
STOP = set("""these those might should could their there where being about since below above after before other
first second third figure table chapter section which would while however using example given under different
because through following between consider results instead called corresponding therefore simply number shows
shown large small approach assume often important problem methods model models learning method training
based general paper value values order within version without neural previous several better over where
having only authors copyright rights reserved permission contents references printing permitted screen
available examples sample later possible function problem systems every anyone always working found around
also doing information state becomes provides significant again itself thus until works along presented
discuss described further typically makes defined present similar choose before introduction conclusion
including another either greater already case three higher smaller that have making means sometimes
needs particular simply languages language according terms naturally certain longer output details implementation
experiments experiment exercises questions summary performance pages above included relevant following
probably remainder appendix datasets several rather point consider available presented conclusions
often well below setting interesting respective although easiest another description further details""".split())
NOISE = re.compile(r"http|www\.|copyright|arxiv|doi:|\b(?:references|bibliography|isbn|chapter|section|appendix)\b|@|\.{3}|�|■|•|□|\b\d{4}[a-z]?\b|[\x00-\x08]|\b(\w+)(?:\s+\1\b){2,}|([a-z]{2,})\2\2|\d[A-Z][a-z]|=\s*\S+.*=|\[[^\]]*\d[^\]]*\]", re.I)


def excerpts(course, lesson):
    first = lesson["first"]
    pages = course.execute("SELECT page,text FROM pages WHERE page BETWEEN ? AND ? ORDER BY page",
                           (first, min(lesson["last"], first + 4))).fetchall()
    sample = [(page, re.sub(r"(?<=[a-z])-\s*\n(?=[a-z])", "", raw)) for page, raw in pages]
    if not lesson["section"]:
        return sample
    headings = course.execute("""SELECT id,number,title FROM sections WHERE page=? AND unit=? ORDER BY id""",
                              (first, lesson["unit"])).fetchall()
    text = sample[0][1]
    for key, number, title in headings:
        marker = r"[\s.]+".join(re.escape(word) for word in title.split())
        prefix = re.escape(number) + r"\.?\s+" if number else ""
        heading = re.search(r"(?im)^\s*" + prefix + marker + r"\s*(?:\n|$)", text)
        if not heading:
            continue
        if key == lesson["section"]:
            text = text[heading.end():]
        elif key > lesson["section"]:
            text = text[:heading.start()]
            break
    sample[0] = (first, text)
    return sample


def source_sentence(pages, title):
    wanted = set(WORD.findall(title.lower())) - STOP
    candidates, frequency = [], Counter()
    for page, raw in pages:
        text = re.sub(r"\s+", " ", raw).strip()
        for match in re.finditer(r"(?:^|(?<=[.!?])\s+)([A-Z][^?!]{35,240}?[.!?])(?=\s|$)", text):
            sentence = match.group(1)
            if NOISE.search(sentence) or len(sentence.split()) < 9:
                continue
            words = [word.lower() for word in WORD.findall(sentence)
                     if word.lower() not in STOP and not word.endswith("-")]
            if len(set(words)) < 2 or sum(char.isalpha() for char in sentence) < len(sentence) * .71:
                continue
            frequency.update(words)
            candidates.append((page, sentence, words))
    if not candidates:
        return None
    def score(candidate):
        page, sentence, words = candidate
        return (len(wanted.intersection(words)) * 4 + int(bool(re.search(r" is | are | means | when | because ", sentence)))
                - abs(125 - len(sentence)) / 100 - .2 * (page - pages[0][0]))
    page, sentence, words = max(candidates, key=score)
    if wanted and not wanted.intersection(words):
        return None
    candidates = [word for word in words if word not in title.lower() and len(word)>=6]
    if not candidates:
        return None
    answer = max(candidates, key=lambda word: (frequency[word], len(word)))
    distractors = [term for term, count in frequency.most_common() if term not in words and len(term) > 5]
    if len(distractors) < 2:
        return None
    blank = re.sub(r"\b" + re.escape(answer) + r"\b", "_____", sentence, flags=re.I)
    if blank == sentence:
        return None
    return choice("Which term completes this passage?\n\n“" + blank + "”", answer, distractors[:3],
                  f"Read the surrounding argument on page {page:,}. Look for the role the missing term plays.",
                  sentence, page)


def paper_question(unit, page):
    alternatives = [claim for start, claim in PAPERS.items() if start != unit]
    wrong = Random(unit).sample(alternatives, 3)
    return choice("Which contribution best matches this paper?", PAPERS[unit], wrong,
                  "Start with the abstract and conclusion. Identify what the authors changed.", PAPERS[unit], page)


def applied_task(pages, title):
    for page, text in pages:
        code = re.search(r"(?m)^\s*def\s+([a-zA-Z_]\w*)\(", text)
        if code:
            return written(f"Trace {code[1]}() on page {page:,}. Pick a small input, predict the result, then check your prediction.",
                           ["Record the input and expected return value or shape.", "Show one intermediate state or line that changes it.",
                            "Paste the observed result or walk through the computation by hand."],
                           "Trace one call before you try a whole batch. Keep shapes and values separate.",
                           "Check that your example exercises the code path you intended. Revisit the first line where your prediction differed.", page)
        # A running sentence like “Figure 3 shows…” may refer to artwork on another page.
        diagram = re.search(r"(?m)^\s*((?i:Figure|Fig\.?|Table)[ \t]+\d+(?:\.\d+){0,3})"
                            r"(?=[:|]|[.](?:\s|$)|[ \t]+[A-Z0-9(|:“–—])", text)
        if diagram:
            ref = diagram[1]
            return written(f"Read {ref} on page {page:,}. What does it show about “{title}”, and what would be a misleading interpretation?",
                           ["Name the quantities or components being compared.", "Describe one specific relationship shown.",
                            "Give a limitation or an alternative explanation."],
                           "Read the labels first. Follow one connection or compare a single pair of entries before interpreting the whole result.",
                           "Check your claim against the caption. Separate the directly visible relationship from the inference you drew.", page)
        equation = re.search(r"(?m)(?:[=∝≤≥∑∫∥→]|∇).{1,110}\s*\((\d+\.\d+)\)\s*$", text)
        if equation:
            return written(f"Reconstruct equation ({equation[1]}) on page {page:,} in your own notation. Test it on a simple case.",
                           ["Identify each symbol and the assumptions.", "Show one derivation step or substitution.",
                            "Check dimensions, units or the value at a boundary."],
                           "Set a variable to zero or one if the assumptions allow it. Work out what the formula should do first.",
                           "Compare each term with the printed equation. Look for a missing sign, factor, index or condition.", page)
    return None


def reading(course, lesson):
    unit = lesson["unit"]
    title = lesson["title"].split(" · Part ")[0]
    paper = lesson["kind"] == "Paper"
    overview = lesson["id"] == f"read-{unit}-1" if paper else not lesson["section"]
    pages = excerpts(course, lesson)
    page = lesson["focus"]
    steps = []
    reference = title in ("Index", "Foreword", "References", "Bibliography")
    if paper and overview:
        steps.append(paper_question(unit, page))
    elif not overview and not reference:
        recall = source_sentence(pages, title)
        if recall:
            steps.append(recall)
    if reference or (overview and not paper):
        prompt = "Choose a topic listed here. Which passage or cited work would you use to answer a specific question about it?"
        criteria = ["Write your question.", "Name the chapter or reference and its page.", "Explain why it is relevant."]
        explanation = "Use the contents, index or citations to trace one idea back to its source."
        hint = "Pick a claim you would want to check before using it in a project."
        feedback = "Confirm the passage actually answers your question. Save the page number with your conclusion."
    elif paper:
        explanation = "Read the evidence behind this claim. " + PAPERS[unit] if not overview else (
            "Scan the title, abstract and conclusion. Identify the research question before you inspect any plots or formulas.")
        prompt = f"What evidence in “{title}” would you need to reproduce the authors’ reasoning?"
        criteria = ["Name a concrete claim and its page.", "Describe the evidence or comparison.",
                    "Propose one test or counterexample that could change your conclusion."]
        hint = "Choose one figure, prediction or experiment. Describe what you would keep fixed."
        feedback = "Reconstruct the comparison with the page closed. Check the inputs, baseline and limitation against the original."
    else:
        chapter = course.execute("""SELECT number FROM sections WHERE unit=? AND layer='chapter' AND page<=?
                                    ORDER BY page DESC,id DESC LIMIT 1""", (unit, lesson["first"])).fetchone()
        explanation = CHAPTERS[unit][int(chapter[0])-1] if chapter else (
            "Use the opening pages to identify what the author assumes you know and where the book develops its main idea.")
        prompt = f"Explain “{title}” with an example of your own. What would change if you altered one assumption?"
        criteria = ["Identify a specific idea or expression on the page.", "Work through one original example.",
                    "Check the result against the source and state one limitation."]
        hint = "Use a tiny input. Write what you expect before working it out."
        feedback = "Check the definition and every step against the source. Keep the condition that changed the result in your notes."
    applied = None if overview or reference else applied_task(pages, title)
    if applied:
        steps.append(applied)
        steps.sort(key=lambda step: step["page"])
    elif not steps or paper and overview:
        steps.append(written(prompt, criteria, hint, feedback, page))
    return dict(explanation=explanation, steps=steps)


def exercise(course, lesson):
    if lesson["exercise"] == "source":
        return reading(course, lesson)
    if lesson["kind"] == "Boss":
        name, steps = BOSSES[lesson["phase"]]
        return {"explanation": "Use the questions to check what you can recall. Each one links to the relevant page if you get stuck.", "steps": steps}
    return ACTIVITIES[lesson["exercise"]]
