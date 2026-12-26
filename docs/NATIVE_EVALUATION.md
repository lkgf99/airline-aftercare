# 原生轨道与扩展轨道

本次没有执行本文件的任务级评测。它涉及完整环境、模型费用及整段业务交互，不属于默认授权的静态/隔离单元检查。

## 原生轨道

1. 在单独目录取得完整上游仓库，固定 `9daa383b5fe51615248e320759c86a9e100ba5fa`；保留其 uv.lock，并按上游要求安装文本/开发环境。
2. 使用上游原生 `llm_agent`、airline任务、policy和工具先保存基线；记录模型、user模型、任务包、重复次数、seed及预算。
3. 将本项目根目录加入该环境的 PYTHONPATH，不能加入 vendor/tau2/src。
4. 使用该完整上游环境的 Python 执行本项目脚本：

```powershell
$env:PYTHONPATH='D:/Resitory/airline-aftercare'
# <tau-python> 指完整上游环境的解释器，不是本项目的vendored子集。
<tau-python> D:/Resitory/airline-aftercare/scripts/native_entry.py --allow-model-calls run --domain airline --agent aftercare_native --agent-llm <model> --user-llm <user-model> --num-tasks 5 --num-trials 3
```

需明确授权后再执行，且按实际安装版本核对CLI参数。当前适配器是复用原生LLMAgent并添加业务检查清单，不把原生运行接成扩展服务，也不宣称已验证改善。

原生50个英文源任务为公开回归集。该提交任务reward_basis为DB+COMMUNICATE，NL断言不因存在就自动计分。金标actions主要用于构造目标DB，不是要求逐条模仿。

## 扩展轨道

本项目实际应用使用扩展业务服务，新增手续费、方案确认、库存一致性和持久化；不伪装成原生环境。因此隔离测试报告与原生成绩分开。

组件报告在 output/component-evaluation.json。它只检查离线解析字段和3条检索冒烟查询，不调用模型、不检查完整聊天到订单执行链路。

后续若明确要求整段评测，再用独立编写且未参与调参的情景测试费用/确认/故障轨迹，报告每个分子分母、数据性质、环境、规则与模型版本。不能用原生最终DB hash代替过程权限检查。
