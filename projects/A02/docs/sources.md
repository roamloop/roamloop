# 为什么保留三套结果

[SkillsBench 论文](https://arxiv.org/abs/2602.12670)和[开源基准](https://github.com/benchflow-ai/skillsbench)已经把技能能否提升真实任务表现做得很深。这里缩小到版本迁移时，删掉自己的一段指令会丢掉哪些任务。没有复用其题库。对照同样的文件格式、同样的种子以及另一组完全相同的输入 token。

[Skill Creator](https://github.com/anthropics/claude-plugins-official/blob/main/plugins/skill-creator/skills/skill-creator/SKILL.md)有自己的技能迭代流程。[有人在 V2EX 追问技能和提示词的区别](https://www.v2ex.com/t/1238642)。本实验只覆盖直接放进系统提示的文字步骤。工具调用、权限、技能发现都需要另测。

[Zhong 等人在 EMNLP 2020 提出的 SQL 测试集评估](https://aclanthology.org/2020.emnlp-main.29/)指出，比较不同数据库中的执行结果更接近检验查询语义。此处两类变表是程序生成的小型检查，一条查询三表皆中过也不能证明一定正确。

内置题目、变表规则和网页均由本项目撰写。模型与可选依赖单独安装。用到的参考实现与外部库没有随页面打包。
