# Phase 0 Inventory: NeuTTS Mini 1 GGUF + Runtime

## neutts-backbone-q8_0.gguf — 130 tensors, 52816 KB

- `GGUF.version` = [3]
- `GGUF.tensor_count` = [130]
- `GGUF.kv_count` = [53]
- `general.architecture` = [20] [103 101 110 101 114  97 108  46  97 114  99 104 105 116 101  99 116 117
 114 101] [8] [7] [109 105 110 105 116 116 115]
- `general.name` = [12] [103 101 110 101 114  97 108  46 110  97 109 101] [8] [15] [ 78 101 117  84  84  83  32  98  97  99 107  98 111 110 101]
- `minitts.xdim` = [12] [109 105 110 105 116 116 115  46 120 100 105 109] [4] [96]
- `minitts.d` = [9] [109 105 110 105 116 116 115  46 100] [4] [512]
- `minitts.layers` = [14] [109 105 110 105 116 116 115  46 108  97 121 101 114 115] [4] [9]
- `minitts.heads` = [13] [109 105 110 105 116 116 115  46 104 101  97 100 115] [4] [8]
- `minitts.ffn` = [11] [109 105 110 105 116 116 115  46 102 102 110] [4] [2048]
- `minitts.head_depth` = [18] [109 105 110 105 116 116 115  46 104 101  97 100  95 100 101 112 116 104] [4] [4]
- `minitts.head_width` = [18] [109 105 110 105 116 116 115  46 104 101  97 100  95 119 105 100 116 104] [4] [512]
- `minitts.z_dim` = [13] [109 105 110 105 116 116 115  46 122  95 100 105 109] [4] [128]
- `minitts.table_size` = [18] [109 105 110 105 116 116 115  46 116  97  98 108 101  95 115 105 122 101] [4] [4183]
- `minitts.ids.lang0` = [17] [109 105 110 105 116 116 115  46 105 100 115  46 108  97 110 103  48] [4] [4001]
- `minitts.ids.text_unit` = [21] [109 105 110 105 116 116 115  46 105 100 115  46 116 101 120 116  95 117
 110 105 116] [4] [4010]
- `minitts.ids.timestamps` = [22] [109 105 110 105 116 116 115  46 105 100 115  46 116 105 109 101 115 116
  97 109 112 115] [4] [4011]
- `minitts.ids.ev0` = [15] [109 105 110 105 116 116 115  46 105 100 115  46 101 118  48] [4] [4012]
- `minitts.ids.n_ipa` = [17] [109 105 110 105 116 116 115  46 105 100 115  46 110  95 105 112  97] [4] [60]
- `minitts.frames.k` = [16] [109 105 110 105 116 116 115  46 102 114  97 109 101 115  46 107] [4] [96]
- `minitts.frames.scale` = [20] [109 105 110 105 116 116 115  46 102 114  97 109 101 115  46 115  99  97
 108 101] [6] [1.148017]
- `minitts.loop.a` = [14] [109 105 110 105 116 116 115  46 108 111 111 112  46  97] [4] [3]
- `minitts.loop.b` = [14] [109 105 110 105 116 116 115  46 108 111 111 112  46  98] [4] [6]
- `minitts.loop.n` = [14] [109 105 110 105 116 116 115  46 108 111 111 112  46 110] [4] [2]
- `minitts.loop.use` = [16] [109 105 110 105 116 116 115  46 108 111 111 112  46 117 115 101] [4] [1]
- `minitts.loop.mode` = [17] [109 105 110 105 116 116 115  46 108 111 111 112  46 109 111 100 101] [8] [5] [114  97 110 103 101]
- `minitts.settings.steps` = [22] [109 105 110 105 116 116 115  46 115 101 116 116 105 110 103 115  46 115
 116 101 112 115] [4] [4]
- `minitts.settings.temp` = [21] [109 105 110 105 116 116 115  46 115 101 116 116 105 110 103 115  46 116
 101 109 112] [12] [0.3]
- `minitts.settings.text` = [21] [109 105 110 105 116 116 115  46 115 101 116 116 105 110 103 115  46 116
 101 120 116] [12] [1.]
- `minitts.settings.voice` = [22] [109 105 110 105 116 116 115  46 115 101 116 116 105 110 103 115  46 118
 111 105  99 101] [12] [0.3]
- `minitts.settings.ref_gap` = [24] [109 105 110 105 116 116 115  46 115 101 116 116 105 110 103 115  46 114
 101 102  95 103  97 112] [7] [ True]
- `minitts.settings.dur_floor` = [26] [109 105 110 105 116 116 115  46 115 101 116 116 105 110 103 115  46 100
 117 114  95 102 108 111 111 114] [4] [8]
- `minitts.settings.event_temp` = [27] [109 105 110 105 116 116 115  46 115 101 116 116 105 110 103 115  46 101
 118 101 110 116  95 116 101 109 112] [12] [1.]
- `minitts.post.tag` = [16] [109 105 110 105 116 116 115  46 112 111 115 116  46 116  97 103] [8] [4] [ 97 102 102  72]
- `minitts.settings.max_frames_cap` = [31] [109 105 110 105 116 116 115  46 115 101 116 116 105 110 103 115  46 109
  97 120  95 102 114  97 109 101 115  95  99  97 112] [4] [375]
- `minitts.spm.unk_id` = [18] [109 105 110 105 116 116 115  46 115 112 109  46 117 110 107  95 105 100] [4] [0]
- `minitts.spm.byte_fallback` = [25] [109 105 110 105 116 116 115  46 115 112 109  46  98 121 116 101  95 102
  97 108 108  98  97  99 107] [7] [ True]
- `minitts.spm.normalizer` = [22] [109 105 110 105 116 116 115  46 115 112 109  46 110 111 114 109  97 108
 105 122 101 114] [8] [8] [105 100 101 110 116 105 116 121]
- `minitts.spm.add_dummy_prefix` = [28] [109 105 110 105 116 116 115  46 115 112 109  46  97 100 100  95 100 117
 109 109 121  95 112 114 101 102 105 120] [7] [False]
- `minitts.spm.remove_extra_whitespaces` = [36] [109 105 110 105 116 116 115  46 115 112 109  46 114 101 109 111 118 101
  95 101 120 116 114  97  95 119 104 105 116 101 115 112  97  99 101 115] [7] [Fal
- `minitts.spm.escape_whitespaces` = [30] [109 105 110 105 116 116 115  46 115 112 109  46 101 115  99  97 112 101
  95 119 104 105 116 101 115 112  97  99 101 115] [7] [ True]
- `minitts.spm.hangul_pua` = [22] [109 105 110 105 116 116 115  46 115 112 109  46 104  97 110 103 117 108
  95 112 117  97] [7] [ True]
- `minitts.qwen.model` = [18] [109 105 110 105 116 116 115  46 113 119 101 110  46 109 111 100 101 108] [8] [4] [103 112 116  50]
- `minitts.qwen.pre` = [16] [109 105 110 105 116 116 115  46 113 119 101 110  46 112 114 101] [8] [5] [113 119 101 110  50]
- `general.quantization_version` = [28] [103 101 110 101 114  97 108  46 113 117  97 110 116 105 122  97 116 105
 111 110  95 118 101 114 115 105 111 110] [4] [2]

| Tensor | Shape (GGUF order) |
|---|---|
| `blocks.0.ln1.bias` | [np.uint64(512)] |
| `blocks.0.ln1.weight` | [np.uint64(512)] |
| `blocks.0.ln2.bias` | [np.uint64(512)] |
| `blocks.0.ln2.weight` | [np.uint64(512)] |
| `blocks.0.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.0.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.0.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.0.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `blocks.1.ln1.bias` | [np.uint64(512)] |
| `blocks.1.ln1.weight` | [np.uint64(512)] |
| `blocks.1.ln2.bias` | [np.uint64(512)] |
| `blocks.1.ln2.weight` | [np.uint64(512)] |
| `blocks.1.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.1.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.1.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.1.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `blocks.2.ln1.bias` | [np.uint64(512)] |
| `blocks.2.ln1.weight` | [np.uint64(512)] |
| `blocks.2.ln2.bias` | [np.uint64(512)] |
| `blocks.2.ln2.weight` | [np.uint64(512)] |
| `blocks.2.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.2.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.2.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.2.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `blocks.3.ln1.bias` | [np.uint64(512)] |
| `blocks.3.ln1.weight` | [np.uint64(512)] |
| `blocks.3.ln2.bias` | [np.uint64(512)] |
| `blocks.3.ln2.weight` | [np.uint64(512)] |
| `blocks.3.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.3.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.3.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.3.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `blocks.4.ln1.bias` | [np.uint64(512)] |
| `blocks.4.ln1.weight` | [np.uint64(512)] |
| `blocks.4.ln2.bias` | [np.uint64(512)] |
| `blocks.4.ln2.weight` | [np.uint64(512)] |
| `blocks.4.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.4.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.4.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.4.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `blocks.5.ln1.bias` | [np.uint64(512)] |
| `blocks.5.ln1.weight` | [np.uint64(512)] |
| `blocks.5.ln2.bias` | [np.uint64(512)] |
| `blocks.5.ln2.weight` | [np.uint64(512)] |
| `blocks.5.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.5.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.5.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.5.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `blocks.6.ln1.bias` | [np.uint64(512)] |
| `blocks.6.ln1.weight` | [np.uint64(512)] |
| `blocks.6.ln2.bias` | [np.uint64(512)] |
| `blocks.6.ln2.weight` | [np.uint64(512)] |
| `blocks.6.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.6.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.6.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.6.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `blocks.7.ln1.bias` | [np.uint64(512)] |
| `blocks.7.ln1.weight` | [np.uint64(512)] |
| `blocks.7.ln2.bias` | [np.uint64(512)] |
| `blocks.7.ln2.weight` | [np.uint64(512)] |
| `blocks.7.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.7.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.7.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.7.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `blocks.8.ln1.bias` | [np.uint64(512)] |
| `blocks.8.ln1.weight` | [np.uint64(512)] |
| `blocks.8.ln2.bias` | [np.uint64(512)] |
| `blocks.8.ln2.weight` | [np.uint64(512)] |
| `blocks.8.o.weight` | [np.uint64(512), np.uint64(512)] |
| `blocks.8.qkv.weight` | [np.uint64(512), np.uint64(1536)] |
| `blocks.8.w1.weight` | [np.uint64(512), np.uint64(2048)] |
| `blocks.8.w2.weight` | [np.uint64(2048), np.uint64(512)] |
| `bos` | [np.uint64(512)] |
| `emb.weight` | [np.uint64(512), np.uint64(4183)] |
| `ev.bias` | [np.uint64(111)] |
| `ev.weight` | [np.uint64(128), np.uint64(111)] |
| `head.blocks.0.ada.1.bias` | [np.uint64(1536)] |
| `head.blocks.0.ada.1.weight` | [np.uint64(512), np.uint64(1536)] |
| `head.blocks.0.ln.bias` | [np.uint64(512)] |
| `head.blocks.0.ln.weight` | [np.uint64(512)] |
| `head.blocks.0.mlp.0.bias` | [np.uint64(512)] |
| `head.blocks.0.mlp.0.weight` | [np.uint64(512), np.uint64(512)] |
| `head.blocks.0.mlp.2.bias` | [np.uint64(512)] |
| `head.blocks.0.mlp.2.weight` | [np.uint64(512), np.uint64(512)] |
| `head.blocks.1.ada.1.bias` | [np.uint64(1536)] |
| `head.blocks.1.ada.1.weight` | [np.uint64(512), np.uint64(1536)] |
| `head.blocks.1.ln.bias` | [np.uint64(512)] |
| `head.blocks.1.ln.weight` | [np.uint64(512)] |
| `head.blocks.1.mlp.0.bias` | [np.uint64(512)] |
| `head.blocks.1.mlp.0.weight` | [np.uint64(512), np.uint64(512)] |
| `head.blocks.1.mlp.2.bias` | [np.uint64(512)] |
| `head.blocks.1.mlp.2.weight` | [np.uint64(512), np.uint64(512)] |
| `head.blocks.2.ada.1.bias` | [np.uint64(1536)] |
| `head.blocks.2.ada.1.weight` | [np.uint64(512), np.uint64(1536)] |
| `head.blocks.2.ln.bias` | [np.uint64(512)] |
| `head.blocks.2.ln.weight` | [np.uint64(512)] |
| `head.blocks.2.mlp.0.bias` | [np.uint64(512)] |
| `head.blocks.2.mlp.0.weight` | [np.uint64(512), np.uint64(512)] |
| `head.blocks.2.mlp.2.bias` | [np.uint64(512)] |
| `head.blocks.2.mlp.2.weight` | [np.uint64(512), np.uint64(512)] |
| `head.blocks.3.ada.1.bias` | [np.uint64(1536)] |
| `head.blocks.3.ada.1.weight` | [np.uint64(512), np.uint64(1536)] |
| `head.blocks.3.ln.bias` | [np.uint64(512)] |
| `head.blocks.3.ln.weight` | [np.uint64(512)] |
| `head.blocks.3.mlp.0.bias` | [np.uint64(512)] |
| `head.blocks.3.mlp.0.weight` | [np.uint64(512), np.uint64(512)] |
| `head.blocks.3.mlp.2.bias` | [np.uint64(512)] |
| `head.blocks.3.mlp.2.weight` | [np.uint64(512), np.uint64(512)] |
| `head.cond.bias` | [np.uint64(512)] |
| `head.cond.weight` | [np.uint64(128), np.uint64(512)] |
| `head.fada.1.bias` | [np.uint64(1024)] |
| `head.fada.1.weight` | [np.uint64(512), np.uint64(1024)] |
| `head.inp.bias` | [np.uint64(512)] |
| `head.inp.weight` | [np.uint64(96), np.uint64(512)] |
| `head.out.bias` | [np.uint64(96)] |
| `head.out.weight` | [np.uint64(512), np.uint64(96)] |
| `head.times.0.freq` | [np.uint64(128)] |
| `head.times.0.mlp.0.bias` | [np.uint64(512)] |
| `head.times.0.mlp.0.weight` | [np.uint64(256), np.uint64(512)] |
| `head.times.0.mlp.2.bias` | [np.uint64(512)] |
| `head.times.0.mlp.2.weight` | [np.uint64(512), np.uint64(512)] |
| `head.times.0.mlp.3.alpha` | [np.uint64(512)] |
| `inp.weight` | [np.uint64(96), np.uint64(512)] |
| `ln.bias` | [np.uint64(512)] |
| `ln.weight` | [np.uint64(512)] |
| `loop_gate` | [np.uint64(2)] |
| `zproj.weight` | [np.uint64(512), np.uint64(128)] |
| `frames.mean` | [np.uint64(512)] |
| `frames.down_t` | [np.uint64(512), np.uint64(96)] |
| `frames.up_t` | [np.uint64(96), np.uint64(512)] |

## neutts-decoder-q8_0.gguf — 145 tensors, 23879 KB

- `GGUF.version` = [3]
- `GGUF.tensor_count` = [145]
- `GGUF.kv_count` = [15]
- `general.architecture` = [20] [103 101 110 101 114  97 108  46  97 114  99 104 105 116 101  99 116 117
 114 101] [8] [7] [109 105 110 105 100 101  99]
- `general.name` = [12] [103 101 110 101 114  97 108  46 110  97 109 101] [8] [14] [ 78 101 117  84  84  83  32 100 101  99 111 100 101 114]
- `minidec.d` = [9] [109 105 110 105 100 101  99  46 100] [4] [512]
- `minidec.dim` = [11] [109 105 110 105 100 101  99  46 100 105 109] [4] [512]
- `minidec.layers` = [14] [109 105 110 105 100 101  99  46 108  97 121 101 114 115] [4] [2]
- `minidec.heads` = [13] [109 105 110 105 100 101  99  46 104 101  97 100 115] [4] [8]
- `minidec.ff` = [10] [109 105 110 105 100 101  99  46 102 102] [4] [1280]
- `minidec.window` = [14] [109 105 110 105 100 101  99  46 119 105 110 100 111 119] [4] [96]
- `minidec.c0` = [10] [109 105 110 105 100 101  99  46  99  48] [4] [512]
- `minidec.ratios` = [14] [109 105 110 105 100 101  99  46 114  97 116 105 111 115] [9] [5] [4] [8] [6] [5] [4]
- `minidec.widths` = [14] [109 105 110 105 100 101  99  46 119 105 100 116 104 115] [9] [5] [4] [256] [128] [64] [32]
- `minidec.extra_res` = [17] [109 105 110 105 100 101  99  46 101 120 116 114  97  95 114 101 115] [9] [5] [4] [2] [2] [2] [2]
- `minidec.samples_per_frame` = [25] [109 105 110 105 100 101  99  46 115  97 109 112 108 101 115  95 112 101
 114  95 102 114  97 109 101] [4] [1920]
- `minidec.sample_rate` = [19] [109 105 110 105 100 101  99  46 115  97 109 112 108 101  95 114  97 116
 101] [4] [24000]
- `general.quantization_version` = [28] [103 101 110 101 114  97 108  46 113 117  97 110 116 105 122  97 116 105
 111 110  95 118 101 114 115 105 111 110] [4] [2]

| Tensor | Shape (GGUF order) |
|---|---|
| `norm.mean` | [np.uint64(512)] |
| `norm.std` | [np.uint64(512)] |
| `inp.weight` | [np.uint64(512), np.uint64(512)] |
| `inp.bias` | [np.uint64(512)] |
| `up.weight` | [np.uint64(512), np.uint64(4)] |
| `up.bias` | [np.uint64(512)] |
| `tf.0.n1` | [np.uint64(512)] |
| `tf.0.n2` | [np.uint64(512)] |
| `tf.0.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.0.o` | [np.uint64(512), np.uint64(512)] |
| `tf.0.w1g` | [np.uint64(512), np.uint64(1280)] |
| `tf.0.w1u` | [np.uint64(512), np.uint64(1280)] |
| `tf.0.w2` | [np.uint64(1280), np.uint64(512)] |
| `tf.0.ls1` | [np.uint64(512)] |
| `tf.0.ls2` | [np.uint64(512)] |
| `tf.1.n1` | [np.uint64(512)] |
| `tf.1.n2` | [np.uint64(512)] |
| `tf.1.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.1.o` | [np.uint64(512), np.uint64(512)] |
| `tf.1.w1g` | [np.uint64(512), np.uint64(1280)] |
| `tf.1.w1u` | [np.uint64(512), np.uint64(1280)] |
| `tf.1.w2` | [np.uint64(1280), np.uint64(512)] |
| `tf.1.ls1` | [np.uint64(512)] |
| `tf.1.ls2` | [np.uint64(512)] |
| `tf.norm` | [np.uint64(512)] |
| `conv0.weight` | [np.uint64(512), np.uint64(512), np.uint64(3)] |
| `conv0.bias` | [np.uint64(512)] |
| `st0.act.alpha` | [np.uint64(512)] |
| `st0.act.inv` | [np.uint64(512)] |
| `st0.up.weight` | [np.uint64(512), np.uint64(4096)] |
| `st0.up.bias` | [np.uint64(256)] |
| `st0.res0.a1.alpha` | [np.uint64(256)] |
| `st0.res0.a1.inv` | [np.uint64(256)] |
| `st0.res0.conv1.weight` | [np.uint64(256), np.uint64(128), np.uint64(3)] |
| `st0.res0.conv1.bias` | [np.uint64(128)] |
| `st0.res0.a2.alpha` | [np.uint64(128)] |
| `st0.res0.a2.inv` | [np.uint64(128)] |
| `st0.res0.conv2.weight` | [np.uint64(128), np.uint64(256)] |
| `st0.res0.conv2.bias` | [np.uint64(256)] |
| `st0.res1.a1.alpha` | [np.uint64(256)] |
| `st0.res1.a1.inv` | [np.uint64(256)] |
| `st0.res1.conv1.weight` | [np.uint64(256), np.uint64(128), np.uint64(3)] |
| `st0.res1.conv1.bias` | [np.uint64(128)] |
| `st0.res1.a2.alpha` | [np.uint64(128)] |
| `st0.res1.a2.inv` | [np.uint64(128)] |
| `st0.res1.conv2.weight` | [np.uint64(128), np.uint64(256)] |
| `st0.res1.conv2.bias` | [np.uint64(256)] |
| `st0.res2.a1.alpha` | [np.uint64(256)] |
| `st0.res2.a1.inv` | [np.uint64(256)] |
| `st0.res2.conv1.weight` | [np.uint64(256), np.uint64(128), np.uint64(3)] |
| `st0.res2.conv1.bias` | [np.uint64(128)] |
| `st0.res2.a2.alpha` | [np.uint64(128)] |
| `st0.res2.a2.inv` | [np.uint64(128)] |
| `st0.res2.conv2.weight` | [np.uint64(128), np.uint64(256)] |
| `st0.res2.conv2.bias` | [np.uint64(256)] |
| `st1.act.alpha` | [np.uint64(256)] |
| `st1.act.inv` | [np.uint64(256)] |
| `st1.up.weight` | [np.uint64(256), np.uint64(1536)] |
| `st1.up.bias` | [np.uint64(128)] |
| `st1.res0.a1.alpha` | [np.uint64(128)] |
| `st1.res0.a1.inv` | [np.uint64(128)] |
| `st1.res0.conv1.weight` | [np.uint64(128), np.uint64(64), np.uint64(3)] |
| `st1.res0.conv1.bias` | [np.uint64(64)] |
| `st1.res0.a2.alpha` | [np.uint64(64)] |
| `st1.res0.a2.inv` | [np.uint64(64)] |
| `st1.res0.conv2.weight` | [np.uint64(64), np.uint64(128)] |
| `st1.res0.conv2.bias` | [np.uint64(128)] |
| `st1.res1.a1.alpha` | [np.uint64(128)] |
| `st1.res1.a1.inv` | [np.uint64(128)] |
| `st1.res1.conv1.weight` | [np.uint64(128), np.uint64(64), np.uint64(3)] |
| `st1.res1.conv1.bias` | [np.uint64(64)] |
| `st1.res1.a2.alpha` | [np.uint64(64)] |
| `st1.res1.a2.inv` | [np.uint64(64)] |
| `st1.res1.conv2.weight` | [np.uint64(64), np.uint64(128)] |
| `st1.res1.conv2.bias` | [np.uint64(128)] |
| `st1.res2.a1.alpha` | [np.uint64(128)] |
| `st1.res2.a1.inv` | [np.uint64(128)] |
| `st1.res2.conv1.weight` | [np.uint64(128), np.uint64(64), np.uint64(3)] |
| `st1.res2.conv1.bias` | [np.uint64(64)] |
| `st1.res2.a2.alpha` | [np.uint64(64)] |
| `st1.res2.a2.inv` | [np.uint64(64)] |
| `st1.res2.conv2.weight` | [np.uint64(64), np.uint64(128)] |
| `st1.res2.conv2.bias` | [np.uint64(128)] |
| `st2.act.alpha` | [np.uint64(128)] |
| `st2.act.inv` | [np.uint64(128)] |
| `st2.up.weight` | [np.uint64(128), np.uint64(640)] |
| `st2.up.bias` | [np.uint64(64)] |
| `st2.res0.a1.alpha` | [np.uint64(64)] |
| `st2.res0.a1.inv` | [np.uint64(64)] |
| `st2.res0.conv1.weight` | [np.uint64(64), np.uint64(32), np.uint64(3)] |
| `st2.res0.conv1.bias` | [np.uint64(32)] |
| `st2.res0.a2.alpha` | [np.uint64(32)] |
| `st2.res0.a2.inv` | [np.uint64(32)] |
| `st2.res0.conv2.weight` | [np.uint64(32), np.uint64(64)] |
| `st2.res0.conv2.bias` | [np.uint64(64)] |
| `st2.res1.a1.alpha` | [np.uint64(64)] |
| `st2.res1.a1.inv` | [np.uint64(64)] |
| `st2.res1.conv1.weight` | [np.uint64(64), np.uint64(32), np.uint64(3)] |
| `st2.res1.conv1.bias` | [np.uint64(32)] |
| `st2.res1.a2.alpha` | [np.uint64(32)] |
| `st2.res1.a2.inv` | [np.uint64(32)] |
| `st2.res1.conv2.weight` | [np.uint64(32), np.uint64(64)] |
| `st2.res1.conv2.bias` | [np.uint64(64)] |
| `st2.res2.a1.alpha` | [np.uint64(64)] |
| `st2.res2.a1.inv` | [np.uint64(64)] |
| `st2.res2.conv1.weight` | [np.uint64(64), np.uint64(32), np.uint64(3)] |
| `st2.res2.conv1.bias` | [np.uint64(32)] |
| `st2.res2.a2.alpha` | [np.uint64(32)] |
| `st2.res2.a2.inv` | [np.uint64(32)] |
| `st2.res2.conv2.weight` | [np.uint64(32), np.uint64(64)] |
| `st2.res2.conv2.bias` | [np.uint64(64)] |
| `st3.act.alpha` | [np.uint64(64)] |
| `st3.act.inv` | [np.uint64(64)] |
| `st3.up.weight` | [np.uint64(64), np.uint64(256)] |
| `st3.up.bias` | [np.uint64(32)] |
| `st3.res0.a1.alpha` | [np.uint64(32)] |
| `st3.res0.a1.inv` | [np.uint64(32)] |
| `st3.res0.conv1.weight` | [np.uint64(32), np.uint64(16), np.uint64(3)] |
| `st3.res0.conv1.bias` | [np.uint64(16)] |
| `st3.res0.a2.alpha` | [np.uint64(16)] |
| `st3.res0.a2.inv` | [np.uint64(16)] |
| `st3.res0.conv2.weight` | [np.uint64(16), np.uint64(32)] |
| `st3.res0.conv2.bias` | [np.uint64(32)] |
| `st3.res1.a1.alpha` | [np.uint64(32)] |
| `st3.res1.a1.inv` | [np.uint64(32)] |
| `st3.res1.conv1.weight` | [np.uint64(32), np.uint64(16), np.uint64(3)] |
| `st3.res1.conv1.bias` | [np.uint64(16)] |
| `st3.res1.a2.alpha` | [np.uint64(16)] |
| `st3.res1.a2.inv` | [np.uint64(16)] |
| `st3.res1.conv2.weight` | [np.uint64(16), np.uint64(32)] |
| `st3.res1.conv2.bias` | [np.uint64(32)] |
| `st3.res2.a1.alpha` | [np.uint64(32)] |
| `st3.res2.a1.inv` | [np.uint64(32)] |
| `st3.res2.conv1.weight` | [np.uint64(32), np.uint64(16), np.uint64(3)] |
| `st3.res2.conv1.bias` | [np.uint64(16)] |
| `st3.res2.a2.alpha` | [np.uint64(16)] |
| `st3.res2.a2.inv` | [np.uint64(16)] |
| `st3.res2.conv2.weight` | [np.uint64(16), np.uint64(32)] |
| `st3.res2.conv2.bias` | [np.uint64(32)] |
| `out.act.alpha` | [np.uint64(32)] |
| `out.act.inv` | [np.uint64(32)] |
| `out.conv.weight` | [np.uint64(32), np.uint64(1), np.uint64(7)] |
| `out.conv.bias` | [np.uint64(1)] |
| `latent.winv` | [np.uint64(512), np.uint64(512)] |
| `latent.w_rvq` | [np.uint64(512), np.uint64(512)] |

## neutts-voice-encoder-q8_0.gguf — 109 tensors, 48054 KB

- `GGUF.version` = [3]
- `GGUF.tensor_count` = [109]
- `GGUF.kv_count` = [12]
- `general.architecture` = [20] [103 101 110 101 114  97 108  46  97 114  99 104 105 116 101  99 116 117
 114 101] [8] [8] [118 111 105  99 101 101 110  99]
- `general.name` = [12] [103 101 110 101 114  97 108  46 110  97 109 101] [8] [13] [118 111 105  99 101  32 101 110  99 111 100 101 114]
- `general.license` = [15] [103 101 110 101 114  97 108  46 108 105  99 101 110 115 101] [8] [10] [ 97 112  97  99 104 101  45  50  46  48]
- `general.source.huggingface.repository` = [37] [103 101 110 101 114  97 108  46 115 111 117 114  99 101  46 104 117 103
 103 105 110 103 102  97  99 101  46 114 101 112 111 115 105 116 111 114
 121] [8]
- `voiceenc.dim` = [12] [118 111 105  99 101 101 110  99  46 100 105 109] [4] [512]
- `voiceenc.layers` = [15] [118 111 105  99 101 101 110  99  46 108  97 121 101 114 115] [4] [8]
- `voiceenc.heads` = [14] [118 111 105  99 101 101 110  99  46 104 101  97 100 115] [4] [8]
- `voiceenc.window` = [15] [118 111 105  99 101 101 110  99  46 119 105 110 100 111 119] [4] [250]
- `voiceenc.norm_eps` = [17] [118 111 105  99 101 101 110  99  46 110 111 114 109  95 101 112 115] [6] [1.e-05]
- `voiceenc.ratios` = [15] [118 111 105  99 101 101 110  99  46 114  97 116 105 111 115] [9] [5] [4] [4] [5] [6] [8]
- `voiceenc.sample_rate` = [20] [118 111 105  99 101 101 110  99  46 115  97 109 112 108 101  95 114  97
 116 101] [4] [24000]
- `general.quantization_version` = [28] [103 101 110 101 114  97 108  46 113 117  97 110 116 105 122  97 116 105
 111 110  95 118 101 114 115 105 111 110] [4] [2]

| Tensor | Shape (GGUF order) |
|---|---|
| `conv0.weight` | [np.uint64(7), np.uint64(64)] |
| `conv0.bias` | [np.uint64(64)] |
| `st0.res1.weight` | [np.uint64(192), np.uint64(32)] |
| `st0.res1.bias` | [np.uint64(32)] |
| `st0.res2.weight` | [np.uint64(32), np.uint64(64)] |
| `st0.res2.bias` | [np.uint64(64)] |
| `st0.down.weight` | [np.uint64(512), np.uint64(128)] |
| `st0.down.bias` | [np.uint64(128)] |
| `st1.res1.weight` | [np.uint64(384), np.uint64(64)] |
| `st1.res1.bias` | [np.uint64(64)] |
| `st1.res2.weight` | [np.uint64(64), np.uint64(128)] |
| `st1.res2.bias` | [np.uint64(128)] |
| `st1.down.weight` | [np.uint64(1280), np.uint64(256)] |
| `st1.down.bias` | [np.uint64(256)] |
| `st2.res1.weight` | [np.uint64(768), np.uint64(128)] |
| `st2.res1.bias` | [np.uint64(128)] |
| `st2.res2.weight` | [np.uint64(128), np.uint64(256)] |
| `st2.res2.bias` | [np.uint64(256)] |
| `st2.down.weight` | [np.uint64(3072), np.uint64(512)] |
| `st2.down.bias` | [np.uint64(512)] |
| `st3.res1.weight` | [np.uint64(1536), np.uint64(256)] |
| `st3.res1.bias` | [np.uint64(256)] |
| `st3.res2.weight` | [np.uint64(256), np.uint64(512)] |
| `st3.res2.bias` | [np.uint64(512)] |
| `st3.down.weight` | [np.uint64(8192), np.uint64(1024)] |
| `st3.down.bias` | [np.uint64(1024)] |
| `last.weight` | [np.uint64(3072), np.uint64(512)] |
| `last.bias` | [np.uint64(512)] |
| `tf.0.n1` | [np.uint64(512)] |
| `tf.0.n1b` | [np.uint64(512)] |
| `tf.0.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.0.o` | [np.uint64(512), np.uint64(512)] |
| `tf.0.ls1` | [np.uint64(512)] |
| `tf.0.n2` | [np.uint64(512)] |
| `tf.0.n2b` | [np.uint64(512)] |
| `tf.0.fc1` | [np.uint64(512), np.uint64(2048)] |
| `tf.0.fc2` | [np.uint64(2048), np.uint64(512)] |
| `tf.0.ls2` | [np.uint64(512)] |
| `tf.1.n1` | [np.uint64(512)] |
| `tf.1.n1b` | [np.uint64(512)] |
| `tf.1.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.1.o` | [np.uint64(512), np.uint64(512)] |
| `tf.1.ls1` | [np.uint64(512)] |
| `tf.1.n2` | [np.uint64(512)] |
| `tf.1.n2b` | [np.uint64(512)] |
| `tf.1.fc1` | [np.uint64(512), np.uint64(2048)] |
| `tf.1.fc2` | [np.uint64(2048), np.uint64(512)] |
| `tf.1.ls2` | [np.uint64(512)] |
| `tf.2.n1` | [np.uint64(512)] |
| `tf.2.n1b` | [np.uint64(512)] |
| `tf.2.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.2.o` | [np.uint64(512), np.uint64(512)] |
| `tf.2.ls1` | [np.uint64(512)] |
| `tf.2.n2` | [np.uint64(512)] |
| `tf.2.n2b` | [np.uint64(512)] |
| `tf.2.fc1` | [np.uint64(512), np.uint64(2048)] |
| `tf.2.fc2` | [np.uint64(2048), np.uint64(512)] |
| `tf.2.ls2` | [np.uint64(512)] |
| `tf.3.n1` | [np.uint64(512)] |
| `tf.3.n1b` | [np.uint64(512)] |
| `tf.3.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.3.o` | [np.uint64(512), np.uint64(512)] |
| `tf.3.ls1` | [np.uint64(512)] |
| `tf.3.n2` | [np.uint64(512)] |
| `tf.3.n2b` | [np.uint64(512)] |
| `tf.3.fc1` | [np.uint64(512), np.uint64(2048)] |
| `tf.3.fc2` | [np.uint64(2048), np.uint64(512)] |
| `tf.3.ls2` | [np.uint64(512)] |
| `tf.4.n1` | [np.uint64(512)] |
| `tf.4.n1b` | [np.uint64(512)] |
| `tf.4.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.4.o` | [np.uint64(512), np.uint64(512)] |
| `tf.4.ls1` | [np.uint64(512)] |
| `tf.4.n2` | [np.uint64(512)] |
| `tf.4.n2b` | [np.uint64(512)] |
| `tf.4.fc1` | [np.uint64(512), np.uint64(2048)] |
| `tf.4.fc2` | [np.uint64(2048), np.uint64(512)] |
| `tf.4.ls2` | [np.uint64(512)] |
| `tf.5.n1` | [np.uint64(512)] |
| `tf.5.n1b` | [np.uint64(512)] |
| `tf.5.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.5.o` | [np.uint64(512), np.uint64(512)] |
| `tf.5.ls1` | [np.uint64(512)] |
| `tf.5.n2` | [np.uint64(512)] |
| `tf.5.n2b` | [np.uint64(512)] |
| `tf.5.fc1` | [np.uint64(512), np.uint64(2048)] |
| `tf.5.fc2` | [np.uint64(2048), np.uint64(512)] |
| `tf.5.ls2` | [np.uint64(512)] |
| `tf.6.n1` | [np.uint64(512)] |
| `tf.6.n1b` | [np.uint64(512)] |
| `tf.6.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.6.o` | [np.uint64(512), np.uint64(512)] |
| `tf.6.ls1` | [np.uint64(512)] |
| `tf.6.n2` | [np.uint64(512)] |
| `tf.6.n2b` | [np.uint64(512)] |
| `tf.6.fc1` | [np.uint64(512), np.uint64(2048)] |
| `tf.6.fc2` | [np.uint64(2048), np.uint64(512)] |
| `tf.6.ls2` | [np.uint64(512)] |
| `tf.7.n1` | [np.uint64(512)] |
| `tf.7.n1b` | [np.uint64(512)] |
| `tf.7.qkv` | [np.uint64(512), np.uint64(1536)] |
| `tf.7.o` | [np.uint64(512), np.uint64(512)] |
| `tf.7.ls1` | [np.uint64(512)] |
| `tf.7.n2` | [np.uint64(512)] |
| `tf.7.n2b` | [np.uint64(512)] |
| `tf.7.fc1` | [np.uint64(512), np.uint64(2048)] |
| `tf.7.fc2` | [np.uint64(2048), np.uint64(512)] |
| `tf.7.ls2` | [np.uint64(512)] |
| `down.weight` | [np.uint64(2048), np.uint64(512)] |

## Runtime C++ (core model files, in neutts-port clone)

- `runtime/src/runtime/models/minitts/minitts.cpp` — 2896 lines, 128 KB
- `runtime/src/runtime/models/minitts/minitts.h` — 276 lines, 8 KB
- `runtime/src/runtime/models/minitts/minidec.cpp` — 926 lines, 40 KB
- `runtime/src/runtime/models/minitts/minidec.h` — 100 lines, 4 KB
- `runtime/src/runtime/models/minitts/ops.cpp` — 319 lines, 14 KB
- `runtime/src/runtime/models/minitts/ops.h` — 32 lines, 0 KB
- `runtime/src/runtime/models/minitts/voice_encoder.cpp` — 159 lines, 7 KB
- `runtime/src/runtime/models/minitts/voice_make.cpp` — 786 lines, 32 KB
- `runtime/src/engine/neutts_mini.cpp` — 1467 lines, 60 KB
- `runtime/include/neutts.h` — 216 lines, 12 KB
- `runtime/src/neutts.cpp` — 596 lines, 25 KB
- `runtime/src/written_text.cpp` — 924 lines, 50 KB
- **Total core: 8697 lines, 387 KB**

Text frontend (9-language normalisers + ICU num2words + tokenizers) lives under `runtime/src/runtime/text/` — several hundred files; an ONNX port must re-implement or port the English subset at minimum.
