# 录音导入样例

`pacific-ocean.wav` 是用于录音导入冒烟流程的语音样例，时长 3 秒，采样率为 16 kHz，采用单声道。录音原文为：

> The Pacific Ocean is the largest ocean on Earth.

即“太平洋是地球上最大的海洋”。Local RAG Workbench 贡献者将这句话及生成的录音按 [CC0 1.0 通用公共领域贡献声明](https://creativecommons.org/publicdomain/zero/1.0/)发布。WAV 文件使用 FFmpeg 的 libflite `kal` 语音在本机合成，不包含下载的录音。冒烟流程会询问哪个海洋最大，并检查转录文本中是否包含原文“Pacific Ocean”。
