# 按开发顺序理解项目

## 1. 先接底座，不从零重写航司

看 `aftercare/upstream.py`、`vendor/tau2/UPSTREAM.json`、`fixtures.py`。

upstream把固定提交的原始航空代码放到导入路径。demo_world生成符合原FlightDB的显式合成订单。查询调用原AirlineTools；改签报价在独立clone上调用原update_reservation_flights，因此既复用原价差语义，又不在报价阶段改真实存储。

为什么不直接调用原cancel？它不检查资格/确认，且不释放座位。产品模拟执行必须补约束，原生文件则原样保留用于来源追踪。

## 2. 诉求理解与澄清

看 `models.py` 和 `conversation.py` 的 parse_offline、_understand、_align。

RequestPatch约束模型只能提取事实，不能输出confirmed/任意金额执行。离线解析给出可演示的小范围能力，模型模式接OpenAI-compatible接口，但原始客户指令不能成为交易权限。

订单切换会清空上一单事实与来源；日期缺失、多个订单、周几歧义先追问。部分乘机人请求转人工，不能从乘机人列表删除别人来假装拆单。

## 3. 票规证据与方案

看 `policy.py`、`retrieval.py`、`service.py` 的 quote。

默认只有5条可核对的模拟规则，先做适用过滤和稀疏检索；可选dense排名和RRF融合。证据帮助解释，eligibility程序决定资格；模型和检索不能把限制“解释没了”。

费用先让原工具在clone上算票价差，再加入扩展域明示的模拟手续费。保留航段原价，完整行程传给原工具，避免只传变化部分导致误删返程。

## 4. 版本确认与执行

看 service.confirm、_valid_offer、execute，以及 store.transaction。

Offer含订单/库存/规则/需求版本、费用行、有效期及指纹。确认保存在服务端，绑定用户和具体版本。执行只收offer_id和confirmation_id，不收模型自由填的价格。

SQLite BEGIN IMMEDIATE序列化本地世界快照更新，订单、座位、模拟支付、操作记录在一个事务提交。故障注入验证回滚。唯一幂等记录与已完成offer记录防止不同重试键重复办理。

这保证的是单机模拟事务，不是跨航司分布式exactly-once。未来真实provider有超时不确定时，必须先核对，不能把本地成功等同航司已出票。

## 5. 会话记忆与恢复

看 conversation.chat、_run_turn。

同会话90秒持久化租约防止并发轮次互相覆盖；版本继续复查。事实和证据长期保留，历史仅最近12条消息，旧轮次用结构化摘要。重启后从SQLite恢复，不依赖进程内聊天变量。

实际模型目前只读取当前消息和结构化事实，没有对历史全量反复拼接。metrics记录真实provider usage（若有）与字符数；字符数不冒充token，不预写成本降低百分比。

## 6. 工作台、评测与简历证据

看 web/、tests/、evaluation.py。

页面有订单、对话、方案明细、明确确认弹窗、适用证据、会话恢复、人工工单与业务事件。动态文本通过textContent写入，避免把消息当HTML执行；API通过同源/会话/CSRF保护本地演示操作。

测试使用隔离数据库和假模型客户端，不连外部服务。组件集是合成模板回归，不是整段Agent成功率。原生适配与计分入口另外保留，本次未执行。

简历可写你新增的事实模型、证据/规则分离、报价版本、幂等事务和可复现测试；上游已实现的搜索与模拟数据明确注明复用。成绩按output报告填写，不使用截图中未经本项目测得的数值。
