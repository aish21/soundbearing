# 0003: Licences of the candidate audio models

- **Date:** 31 December 2026
- **Status:** Finding recorded. The model itself is chosen in Phase 3.
- **Issue:** [#7](https://github.com/aish21/soundbearing/issues/7)

## Context

The classifier will be a pretrained model, fine-tuned and exported. This repository is MIT-licensed, so the candidates' code and weights must allow use, modification and redistribution alongside MIT code. This is a reading of the published terms, not legal advice.

## Findings

| | YAMNet | PANNs | EfficientAT |
|---|---|---|---|
| Code | Apache 2.0 [1] | MIT [3] | MIT [5] |
| Weights | Apache 2.0 [2] | CC BY 4.0 [4] | In the MIT repository's releases; no separate licence stated [5] |
| Trained on | AudioSet | AudioSet | ImageNet, then AudioSet [6] |
| Must do if redistributed | Keep the licence and notices; state changes | Credit the authors; link the licence; state changes | Keep the copyright and licence notice |

**AudioSet.** Google releases the dataset (labels and features) under CC BY 4.0 and the ontology, which defines the class names, under CC BY-SA 4.0 [7]. That licence covers what Google released. It does not settle the copyright of the YouTube videos behind it. All three candidates share this question.

**ImageNet.** No mention of it was found in the PANNs repository or the YAMNet README, so this concerns EfficientAT only. Its terms allow use "only for non-commercial research and educational purposes" [8]. Every small EfficientAT model was pre-trained on it. The only published variant without it is `mn40_as_no_im_pre`, with 68 million parameters, against about 1 million for `mn04_as` and 5 million for `mn10_as` [6]. The terms bind people who accessed the images, and do not mention trained models. Whether they reach the weights is unsettled.

## Answer

Yes: no candidate's stated licence conflicts with MIT. YAMNet and PANNs have the clearer position. EfficientAT carries the unsettled ImageNet question.

## Consequences

- If weights are ever published, they need their own licence notice. The MIT licence in this repository does not replace the originals.
- The AudioSet class list should not be copied in as MIT-licensed content. The sound pack defines its own labels.
- If EfficientAT wins the Phase 3 benchmark, the owner decides whether to accept the ImageNet question.

## What would change it

A changed licence, a stated licence for the EfficientAT weights, or a new candidate model.

## Sources

Read on 31 December 2026.

1. `tensorflow/models` licence file, which lists `/research` as Apache 2.0: <https://github.com/tensorflow/models/blob/master/LICENSE>
2. Kaggle's model listing, every YAMNet variant "Apache 2.0": <https://www.kaggle.com/models/google/yamnet>
3. <https://github.com/qiuqiangkong/audioset_tagging_cnn/blob/master/LICENSE.MIT>
4. Weights on Zenodo, "cc-by-4.0": <https://zenodo.org/records/3987831>
5. <https://github.com/fschmid56/EfficientAT/blob/main/LICENSE> and <https://github.com/fschmid56/EfficientAT/releases>
6. EfficientAT README: "All models available are pre-trained on ImageNet [9] by default (otherwise denoted as 'no_im_pre'), followed by training on AudioSet": <https://github.com/fschmid56/EfficientAT>
7. <https://research.google.com/audioset/download.html>
8. ImageNet terms of access, item 1, as shown on the official dataset card: <https://huggingface.co/datasets/ILSVRC/imagenet-1k>
