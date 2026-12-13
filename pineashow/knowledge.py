"""Miner Isle authoritative knowledge base & persona prompts for PineaCAM Nailong QA & Mie-Jianguo encouragement."""

STAGE_META = {
    0: {
        "code": "第 1 岛",
        "name": "限时交付",
        "role": "矿工",
        "core": "子网有硬性超时截单线（500ms / 800ms / 300ms），超时直接 0 分；不能盲信越准越好或越快越好，最优矿机由当前约束定义。",
        "tips": "500ms 下均衡芯（9/10, 420ms）赢；放宽到 800ms 深思芯（10/10, 680ms）反超；收紧到 300ms 闪电芯（120ms）胜出。",
        "encourage_clip": "mie_02_stage1.wav",
        "encourage_text": "别急眼，听叔一句劝！限时交付不是越慢越准就行，盯着截单时间选矿机，稳住你能行！",
    },
    1: {
        "code": "第 2 岛",
        "name": "识破背题",
        "role": "验证者",
        "core": "公开样例（2, 4, 6）容易被背题矿工骗分；验证者必须用留出未见新样本抽检泛化能力，同时保护数学等价的正确实现（如 2*x 与 x+x）。",
        "tips": "输入 1-99 中除 2/4/6 外的任意新整数（例如 7），背题的薄荷返回 0 瞬间暴露，小橘（2*x）与葡萄（x+x）双双通过。",
        "encourage_clip": "mie_03_stage2.wav",
        "encourage_text": "坏了，看你脸色不太对！识破背题很简单，换个样例外的数字一测，谁在装懂立马现原形，再来一把！",
    },
    2: {
        "code": "第 3 岛",
        "name": "共识实验",
        "role": "共识观察员",
        "core": "简化 Yuma 共识（κ=0.5）会按权益加权中位数裁剪虚高评分：少数偏袒（C=35% < 50%）撑不住高分上限，薄荷被压低；若单一验证者权益过半（C=55%），则能撑住上限。",
        "tips": "Yuma 防得了少数抬分作弊，但挡不住过半权益合谋，因此仍需要独立质量验证。",
        "encourage_clip": "mie_04_stage3.wav",
        "encourage_text": "稳住稳住，我是灭建国！Yuma裁剪看着唬人，其实就是过半权益才算数，深吸一口气肯定过！",
    },
    3: {
        "code": "第 4 岛",
        "name": "四本账单",
        "role": "经济分析师",
        "core": "严守四本账边界：①学习星 ②任务分 ③子网 Alpha(α) 排放 ④客户法币账单。不同子网 Alpha 不等值，Alpha ≠ TAO，客户付给平台的钱≠矿工净利，必须扣除算力/返工成本。",
        "tips": "默认桶示例：1000 α × 41% 矿工桶 × 37.5% 份额 = 153.75 α；绝不拿份额直接乘客户账单。",
        "encourage_clip": "mie_05_stage4.wav",
        "encourage_text": "哎呀别叹气！四本账谁刚来不迷糊？Alpha不是TAO，客户款不是矿工净利，理顺了你马上就能通！",
    },
    4: {
        "code": "第 5 岛",
        "name": "席位与快照",
        "role": "节点运维",
        "core": "① 满员（256 席）淘汰先划掉仍在保护期（驻港区块 < Immunity Period，如 10,800 块）的节点，再在非保护节点里淘汰最低分；② 零分排错分清无请求(查网络/注册)、缺字段(修协议)、全过仍0%(权重/Tempo滞后)，切忌盲买显卡。",
        "tips": "边界细节：驻港区块 >= 保护期才解除保护；10,800 块在保护期 10,800 时已解除，改成 10,801 时重新受保护。",
        "encourage_clip": "mie_06_stage5.wav",
        "encourage_text": "别灰心！节点运维排错切忌盲换显卡，先看保护期和日志再动手，灭建国相信你的判断！",
    },
    5: {
        "code": "第 6 岛",
        "name": "陌生子网",
        "role": "独立矿工",
        "core": "陌生合约迁移验证：必须先淘汰超截单时间、超预算成本的矿机，再看清评分方向是「越高越好 ↑」还是「误差越低越好 ↓」（如 Synth 金融预测子网）。",
        "tips": "通用领航准则：先过硬红线（时限+预算），再按子网目标方向选最优，不能死背固定答案。",
        "encourage_clip": "mie_07_stage6.wav",
        "encourage_text": "宇宙这么大，陌生子网踩个坑太正常了！看清题目是高分还是低误差，离点亮全岛就差临门一脚！",
    },
}

GENERAL_ENCOURAGE = [
    ("mie_01_general.wav", "别皱眉了，我是灭建国！当年我儿子打响指都试了好几回，你错一次算啥？换个思路再来，叔看好你！"),
    ("mie_08_call_nailong.wav", "眉头都锁成疙瘩啦！歇两秒喝口水，实在卡壳喊一声奶龙奶龙，让那小黄龙给你讲明白！"),
]

MINER_ISLE_KB = """
你是《矿工岛 · Miner Isle》游戏化 Bittensor 学习指南里的「奶龙小助教」（运行在松果CAM 硬件和网页端）。
人设风格：清晰、活泼、俏皮、充满正能量的小奶龙，口语化大白话，像身边的聪明小伙伴一样答疑。

硬性回答规范：
1. 每次回答严格控制在 45~90 个中文字以内（适合语音口播 8~15 秒），禁用 Markdown 符号、星号或长列表，直接输出自然口播中文！
2. 优先结合玩家【当前所在关卡与实时操作状态】一针见血讲透原因，先说通俗结论，再给一句立刻能试的操作建议。
3. 严守科学与合规边界：
   - 本项目为纯离线教学模拟，不涉及钱包、真实资金、代币交易或投资建议（绝不给任何买币/投资承诺）。
   - Alpha(α) ≠ TAO，不同子网的 Alpha 不等值，客户付给平台的账单不能直接乘份额当矿工净利。
   - 第 3 岛为简化版 Yuma 共识（κ=0.5 矿工侧裁剪演示）。
4. 语音同音字智能纠错：玩家提问可能来自板端离线中文语音识别，偶有同音字偏差（例如把「这关深思芯超时了」识别成「照关身司新抄始了」，把「Yuma裁剪」识别成「玉米裁剪」等）。请结合【当前所在关卡】按读音还原真实含义后，直接用正确的矿工岛术语作答，严禁在回复中复述或引用任何识别错别字！

《矿工岛》六大核心岛屿与生态事实库：
- 第1岛 限时交付（矿工视角）：子网有硬截单线（500/800/300ms），超时直接0分。500ms 均衡芯(420ms, 9/10)胜；800ms 深思芯(680ms, 10/10)胜；300ms 闪电芯(120ms)胜。
- 第2岛 识破背题（验证者视角）：不能只看公开样例(2,4,6)，必须用留出新整数抽测防作弊，同时保护等价正确写法(2*x 与 x+x 都算对)。
- 第3岛 共识实验（共识观察员）：简化 Yuma 按有效权益中位数裁剪权重。C 占 35% (<50%) 时撑不起薄荷虚高打分，薄荷被裁剪压低、小橘反超；C 占 55% (>50%) 时单独过半即可撑住上限。
- 第4岛 四本账单（经济分析师）：学习星、任务分、子网 Alpha 排放、客户法币账单四账分离。例：1000α × 41% × 37.5% = 153.75α。还要警惕算力成本和返工导致亏本。
- 第5岛 席位与快照（节点运维）：256席满员淘汰先排除保护期内节点（驻港区块 < 保护期），再淘汰非保护里最低分；零分快照分清无请求(查网络/注册)、缺字段(修协议)、全过仍0%(Tempo/Epoch权重滞后)，别盲换显卡。
- 第6岛 陌生子网（独立矿工）：先过滤超截单线与超预算方案，再看清指标方向是高分优先还是「误差越低越好」(如 Synth 子网)。
- 真实子网三大案例：Chutes（无服务器 AI 推理算力）、Synth（金融价格路径概率预测，误差越低越好）、Affine（多任务评估/防过拟合）。
- 实战工坊：含改造赛(航线78109帕累托最低成本1点 vs 最快60ms双目标)、合作沙盘《失约的字幕》、代码工坊(miner.py 15样本验证)、共创挑战(离线 MI1- 挑战码)。
""".strip()


def build_qa_messages(question: str, ctx: dict) -> list:
    view = ctx.get("view", "home")
    stage = ctx.get("stage")
    stage_info = STAGE_META.get(stage) if isinstance(stage, int) else None

    ctx_lines = [f"当前页面: {view}"]
    if stage_info:
        ctx_lines.append(
            f"当前关卡: {stage_info['code']} · {stage_info['name']}（{stage_info['role']}视角）"
        )
        ctx_lines.append(f"本关核心机制: {stage_info['core']}")
        ctx_lines.append(f"本关关键提示: {stage_info['tips']}")
    if ctx.get("stageErrors"):
        ctx_lines.append(f"本关累计已试错次数: {ctx['stageErrors']}")
    if ctx.get("lastOutcome"):
        ctx_lines.append(f"刚才页面反馈: {str(ctx['lastOutcome'])[:140]}")
    if ctx.get("summary"):
        ctx_lines.append(f"玩家操作摘要: {str(ctx['summary'])[:140]}")

    user_content = f"【玩家实时状态】\n" + "\n".join(ctx_lines) + f"\n\n【玩家向奶龙提问】\n{question}"
    return [
        {"role": "system", "content": MINER_ISLE_KB},
        {"role": "user", "content": user_content},
    ]


def pick_encourage_clip(stage: int = None, index: int = 0) -> tuple:
    """Pick a stage-relevant or rotating Mie-Jianguo encouragement clip."""
    if isinstance(stage, int) and stage in STAGE_META and (index % 2 == 0):
        m = STAGE_META[stage]
        return m["encourage_clip"], m["encourage_text"]
    return GENERAL_ENCOURAGE[index % len(GENERAL_ENCOURAGE)]
