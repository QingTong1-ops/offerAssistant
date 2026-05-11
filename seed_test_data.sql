-- ============================================================
-- Offer指南针 测试数据种子脚本
-- 密码均为 123456，bcrypt hash: $2b$12$FNGw4WQ0mbeIcXwwzN7Q1uhi/sGS.Vdia8EY3VBR/62xRaLFTHLNW
-- 执行方式: mysql -h主机 -u用户 -p密码 数据库名 < seed_test_data.sql
-- ============================================================

SET NAMES utf8mb4;

-- ==============================
-- 模块 1：用户中心
-- ==============================

INSERT INTO users (id, phone, email, password_hash, is_active) VALUES
(1, '13800000001', 'zhangsan@example.com',  '$2b$12$FNGw4WQ0mbeIcXwwzN7Q1uhi/sGS.Vdia8EY3VBR/62xRaLFTHLNW', 1),
(2, '13800000002', 'lisi@example.com',      '$2b$12$FNGw4WQ0mbeIcXwwzN7Q1uhi/sGS.Vdia8EY3VBR/62xRaLFTHLNW', 1),
(3, '13800000003', 'wangwu@example.com',    '$2b$12$FNGw4WQ0mbeIcXwwzN7Q1uhi/sGS.Vdia8EY3VBR/62xRaLFTHLNW', 1),
(4, '13800000004', 'zhaoliu@example.com',   '$2b$12$FNGw4WQ0mbeIcXwwzN7Q1uhi/sGS.Vdia8EY3VBR/62xRaLFTHLNW', 1),
(5, '13800000005', 'sunqi@example.com',     '$2b$12$FNGw4WQ0mbeIcXwwzN7Q1uhi/sGS.Vdia8EY3VBR/62xRaLFTHLNW', 1);

INSERT INTO user_profiles (id, user_id, name, school, school_tier, degree, major, graduation_year, target_position, target_city, target_company_tier, internship_count) VALUES
(1, 1, '张三', '清华大学',       '985',    '硕士', '计算机科学与技术', '2027年6月', '后端开发工程师',   '北京', '大厂', 2),
(2, 2, '李四', '浙江大学',       '985',    '本科', '软件工程',         '2026年6月', '算法工程师',       '杭州', '大厂', 1),
(3, 3, '王五', '南京邮电大学',   '双一流', '本科', '计算机科学与技术', '2026年6月', '前端开发工程师',   '上海', '中厂', 0),
(4, 4, '赵六', '哈尔滨工业大学', '985',    '硕士', '人工智能',         '2027年6月', '算法工程师',       '深圳', '大厂', 3),
(5, 5, '孙七', '武汉大学',       '211',    '本科', '软件工程',         '2026年6月', '测试开发工程师',   '杭州', '中厂', 1);

INSERT INTO admins (id, username, password_hash, role) VALUES
(1, 'admin', '$2b$12$FNGw4WQ0mbeIcXwwzN7Q1uhi/sGS.Vdia8EY3VBR/62xRaLFTHLNW', 'super_admin');

-- ==============================
-- 模块 2：岗位门槛库
-- ==============================

INSERT INTO job_requirements (id, direction, company_tier, company_name, position_name, education_requirement, skill_requirements, experience_requirement, bonus_items, semester) VALUES
(1, '后端', '大厂', '阿里巴巴', 'Java后端开发工程师 P5',
 '硕士及以上学历，计算机相关专业，985/211优先',
 '{"required":["Java","Spring Boot","MySQL","Redis","分布式系统"],"preferred":["Kafka","Docker","K8s","微服务架构"]}',
 '2段以上相关实习经历，或1个以上有深度的大型项目',
 '["GitHub活跃","开源贡献","技术博客","ACM获奖"]',
 '2026春招'),

(2, '后端', '大厂', '字节跳动', '后端开发工程师 2-1',
 '本科及以上学历，计算机相关专业',
 '{"required":["Go/Python/Java至少精通一种","MySQL","Redis","消息队列"],"preferred":["微服务","容器化","高并发设计"]}',
 '1-2段大厂实习经历优先',
 '["竞赛获奖","开源项目维护者","全栈能力"]',
 '2026春招'),

(3, '后端', '中厂', '用友网络', 'Java开发工程师',
 '本科及以上学历，计算机相关专业',
 '{"required":["Java","Spring Boot","MySQL"],"preferred":["Redis","Docker","微服务"]}',
 '有项目经验即可，实习经历加分',
 '["技术博客","英语四级以上"]',
 '2026春招'),

(4, '前端', '中厂', '金山办公', '前端开发工程师',
 '本科及以上学历，计算机或设计相关专业',
 '{"required":["HTML/CSS/JS","React或Vue","Git"],"preferred":["TypeScript","Node.js","Webpack"]}',
 '1段以上实习经历或2个完整项目',
 '["UI/UX设计能力","开源组件库贡献","英语六级"]',
 '2026春招'),

(5, '算法', '大厂', '华为', 'AI算法工程师',
 '硕士及以上学历，AI/CS/数学相关专业，985/211优先',
 '{"required":["Python","PyTorch/TensorFlow","机器学习基础","深度学习"],"preferred":["NLP/CV方向论文","大规模数据处理","C++"]}',
 '有顶会论文或相关实习经历',
 '["CCF-A/B论文","Kaggle竞赛","开源模型贡献"]',
 '2026春招'),

(6, '测试', '中厂', '深信服', '测试开发工程师',
 '本科及以上学历，计算机相关专业',
 '{"required":["Python/Java","自动化测试框架","Linux基础"],"preferred":["性能测试","安全测试","CI/CD"]}',
 '有测试实习经历优先',
 '["ISTQB证书","安全攻防经验"]',
 '2026春招');

-- ==============================
-- 模块 2：诊断记录
-- ==============================

INSERT INTO diagnosis_records (id, user_id, target_position, target_company_tier, overall_score, gap_count_critical, gap_count_moderate, suggested_weeks) VALUES
(1, 1, '后端开发工程师', '大厂', 62, 3, 2, 8),
(2, 2, '算法工程师',     '大厂', 45, 4, 3, 12),
(3, 3, '前端开发工程师', '中厂', 71, 1, 3, 4);

INSERT INTO diagnosis_details (id, record_id, dimension, sub_dimension, user_score, target_score, gap, is_changable) VALUES
-- 张三的三诊详情（后端/大厂）
(1,  1, '计算机基础', '操作系统',       7, 9, 2, 1),
(2,  1, '计算机基础', '计算机网络',     6, 8, 2, 1),
(3,  1, '计算机基础', '数据结构与算法', 7, 9, 2, 1),
(4,  1, '计算机基础', '数据库原理',     8, 8, 0, 1),
(5,  1, '编程能力',   'Java掌握',       8, 9, 1, 1),
(6,  1, '编程能力',   '代码规范',       7, 8, 1, 1),
(7,  1, '编程能力',   '调试能力',       7, 8, 1, 1),
(8,  1, '编程能力',   'Git',            8, 7, -1,1),
(9,  1, '项目经验',   '项目规模',       7, 9, 2, 1),
(10, 1, '项目经验',   '技术难点',       6, 8, 2, 1),
(11, 1, '项目经验',   '业务理解',       7, 8, 1, 1),
(12, 1, '项目经验',   '实习经验',       6, 8, 2, 1),
(13, 1, '系统架构',   '分布式理论',     4, 8, 4, 1),
(14, 1, '系统架构',   '微服务',         5, 8, 3, 1),
(15, 1, '系统架构',   '中间件',         5, 7, 2, 1),
(16, 1, '系统架构',   '高并发',         3, 8, 5, 1),
(17, 1, '软技能',     '沟通表达',       8, 8, 0, 1),
(18, 1, '软技能',     '团队协作',       7, 8, 1, 1),
(19, 1, '软技能',     '学习能力',       9, 8, -1,1),
(20, 1, '软技能',     '抗压能力',       7, 8, 1, 1),

-- 李四的诊断详情（算法/大厂）
(21, 2, '计算机基础', '数据结构与算法', 8, 9, 1, 1),
(22, 2, '计算机基础', '数学基础',       5, 9, 4, 1),
(23, 2, '编程能力',   'Python',         9, 9, 0, 1),
(24, 2, '编程能力',   'C++',            4, 7, 3, 1),
(25, 2, '项目经验',   '论文发表',       3, 8, 5, 0),
(26, 2, '项目经验',   '竞赛经历',       5, 8, 3, 1),
(27, 2, '系统架构',   '大规模数据处理', 4, 8, 4, 1),
(28, 2, '系统架构',   '模型部署',       5, 7, 2, 1),

-- 王五的诊断详情（前端/中厂）
(29, 3, '计算机基础', '计算机网络',     7, 7, 0, 1),
(30, 3, '计算机基础', '数据结构',       6, 7, 1, 1),
(31, 3, '编程能力',   'JavaScript',     8, 8, 0, 1),
(32, 3, '编程能力',   'React/Vue',      7, 8, 1, 1),
(33, 3, '项目经验',   '项目数量',       8, 7, -1,1),
(34, 3, '项目经验',   '实习经验',       4, 6, 2, 1),
(35, 3, '系统架构',   '工程化',         5, 6, 1, 1),
(36, 3, '软技能',     '沟通表达',       8, 7, -1,1);

-- ==============================
-- 模块 3：路径规划器
-- ==============================

INSERT INTO learning_paths (id, user_id, diagnosis_id, path_type, title, description, total_weeks) VALUES
-- 张三：主路径（冲刺大厂后端）
(1, 1, 1, 'main', '冲刺阿里/字节后端开发工程师', '以补齐分布式系统和系统设计短板为核心，辅以项目深挖和算法强化', 8),
-- 张三：备选路径（降级中厂）
(2, 1, 1, 'alternative', '中厂后端开发备选方案', '如果大厂冲刺不顺，转投中厂后端岗位，重点巩固Java基础和框架能力', 4),
-- 李四：主路径
(3, 2, 2, 'main', '算法岗全面补强计划', '重点突破数学基础和论文产出的硬伤，兼顾工程落地能力提升', 12);

INSERT INTO path_tasks (id, path_id, week_number, order_in_week, title, description, resource_ids, is_completed) VALUES
-- 张三主路径 week 1-2
(1,  1, 1, 1, 'Redis 核心原理与实战',     '数据结构、持久化、哨兵/集群、缓存穿透/击穿/雪崩解决方案',    '1,2',    0),
(2,  1, 1, 2, '消息队列基础：Kafka入门',  '生产者/消费者模型、分区机制、offset管理、幂等性设计',           '3',      0),
(3,  1, 2, 1, '分布式理论：CAP与BASE',    '一致性模型、分区容错、BASE理论在秒杀场景的应用',                 '4',      0),
(4,  1, 2, 2, '微服务架构入门',           'Spring Cloud核心组件：Eureka/Gateway/Feign，服务拆分原则',     '5',      0),
-- 张三主路径 week 3-4
(5,  1, 3, 1, '高并发设计模式',           '缓存策略、读写分离、异步处理、限流熔断',                         '4,6',    0),
(6,  1, 3, 2, '数据库优化专题',           'MySQL索引优化、SQL调优、分库分表方案',                           '7',      0),
(7,  1, 4, 1, '项目经验深挖',             '将校园项目用STAR法则重写，突出技术难点和量化结果',               NULL,     0),
(8,  1, 4, 2, '算法集中刷题',             'LeetCode Hot 100，重点突破动态规划和图算法',                     '8',      0),

-- 张三备选路径
(9,  2, 1, 1, 'Java基础巩固',             '集合源码、JVM调优、多线程实战',                                  '9',      0),
(10, 2, 1, 2, 'Spring Boot项目实战',      '搭建完整CRUD项目，集成MyBatis/Redis/Swagger',                    '10',     0),
(11, 2, 2, 1, 'MySQL深度应用',            '复杂SQL编写、存储过程、慢查询优化',                               '7',      0),
(12, 2, 2, 2, '简历与面试准备',           'STAR法则优化简历，模拟面试练习',                                  NULL,     0),

-- 李四主路径
(13, 3, 1, 1, '数学基础补强：线性代数',   '矩阵运算、特征值分解、SVD及其在ML中的应用',                       '11',     0),
(14, 3, 1, 2, '数学基础补强：概率论',     '贝叶斯理论、信息论基础、概率图模型',                               '12',     0),
(15, 3, 2, 1, 'C++ 编程能力提升',         'STL深入、内存管理、多线程编程',                                    '13',     0),
(16, 3, 2, 2, '论文阅读与复现',           '精读3篇顶会论文，选择1篇复现代码',                                  NULL,     0),
(17, 3, 3, 1, 'Kaggle竞赛实战',           '参加1个NLP方向Kaggle竞赛，目标Top 20%',                             NULL,     0),
(18, 3, 4, 1, '模型部署与工程化',         '学习ONNX/TensorRT模型转换与优化，Docker部署',                      '14',     0);

INSERT INTO learning_resources (id, direction, topic, title, url, resource_type, cost, difficulty) VALUES
(1,  '后端', 'Redis',    'Redis 深度历险：核心原理与应用实战',       'https://book.douban.com/subject/30386804/',   '书籍',   '付费', '中级'),
(2,  '后端', 'Redis',    'Redis 官方文档',                            'https://redis.io/docs/latest/',               '文档',   '免费', '初级'),
(3,  '后端', 'Kafka',    'Kafka 权威指南',                             'https://book.douban.com/subject/27665114/',   '书籍',   '付费', '中级'),
(4,  '后端', '分布式',   '系统设计面试：内幕指南',                     'https://github.com/donnemartin/system-design-primer', '文档', '免费', '高级'),
(5,  '后端', '微服务',   'Spring Cloud 微服务实战',                    NULL,                                          '书籍',   '付费', '中级'),
(6,  '后端', '高并发',   'Java 并发编程实战',                          'https://book.douban.com/subject/10484692/',   '书籍',   '付费', '高级'),
(7,  '后端', 'MySQL',    '高性能MySQL（第4版）',                       'https://book.douban.com/subject/35231266/',   '书籍',   '付费', '中级'),
(8,  '通用', '算法',     'LeetCode 热题 HOT 100',                      'https://leetcode.cn/problem-list/2cktkvj/',   '题库',   '免费', '中级'),
(9,  '后端', 'Java',     'Java 核心技术 卷I',                          NULL,                                          '书籍',   '付费', '初级'),
(10, '后端', 'Spring',   'Spring Boot 官方入门指南',                   'https://spring.io/guides/gs/spring-boot',     '文档',   '免费', '初级'),
(11, '算法', '数学',     'MIT 18.06 线性代数公开课',                   'https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/', '免费课程', '免费', '中级'),
(12, '算法', '数学',     '概率论与数理统计（浙大版）',                 NULL,                                          '书籍',   '付费', '中级'),
(13, '算法', 'C++',      'C++ Primer（第5版）',                        NULL,                                          '书籍',   '付费', '中级'),
(14, '算法', 'ML工程',  'MLOps 入门指南',                             'https://ml-ops.org/',                         '文档',   '免费', '中级');

-- ==============================
-- 模块 4：题库 + 错题本
-- ==============================

INSERT INTO questions (id, direction, category, question_type, difficulty, title, options, answer, score, dimension) VALUES
-- 选择题
(1, '后端', '计算机基础', 'choice', 'easy',
 'HTTP 协议中，状态码 500 表示什么？',
 '["A. 请求成功","B. 资源未找到","C. 服务器内部错误","D. 请求未授权"]',
 'C', 10, '计算机网络'),

(2, '后端', '计算机基础', 'choice', 'medium',
 '以下哪种不是进程间通信（IPC）的方式？',
 '["A. 管道","B. 信号量","C. 共享内存","D. 远程过程调用(RPC)"]',
 'D', 10, '操作系统'),

(3, '后端', '数据库', 'choice', 'medium',
 'MySQL InnoDB 存储引擎的默认事务隔离级别是？',
 '["A. READ UNCOMMITTED","B. READ COMMITTED","C. REPEATABLE READ","D. SERIALIZABLE"]',
 'C', 10, '数据库原理'),

(4, '后端', 'Java', 'choice', 'easy',
 'Java 中，以下哪个关键字用于实现接口？',
 '["A. extends","B. implements","C. abstract","D. interface"]',
 'B', 10, '编程语言'),

(5, '前端', 'JavaScript', 'choice', 'medium',
 '以下哪个方法可以将 JSON 字符串转换为 JavaScript 对象？',
 '["A. JSON.stringify()","B. JSON.parse()","C. JSON.convert()","D. JSON.object()"]',
 'B', 10, '编程语言'),

-- 实操题
(6, '后端', '算法', 'practice', 'medium',
 '给定一个整数数组 nums 和一个目标值 target，请你在数组中找出和为目标值的两个整数，并返回它们的数组下标。你可以假设每种输入只会对应一个答案。',
 NULL,
 'def twoSum(nums, target):\n    seen = {}\n    for i, num in enumerate(nums):\n        complement = target - num\n        if complement in seen:\n            return [seen[complement], i]\n        seen[num] = i\n    return []',
 20, '数据结构与算法'),

(7, '后端', '系统设计', 'practice', 'hard',
 '请设计一个短链接系统（URL Shortener），支持：1) 将长URL转为短URL  2) 通过短URL跳转到原始长URL。请描述数据库设计、核心算法、高并发处理方案。',
 NULL,
 '核心设计要点：\n1. 使用Base62编码生成短码（62进制从10进制ID转换）\n2. 分布式ID生成器（Snowflake或数据库自增）\n3. 缓存层Redis存储热门映射关系\n4. 数据库主键用自增ID，短码建唯一索引\n5. 高并发通过CDN+反向代理+本地缓存实现',
 30, '系统架构');

INSERT INTO user_answers (id, user_id, question_id, user_answer, is_correct, score_earned, time_spent_seconds) VALUES
(1, 1, 1, 'C', 1, 10,  35),
(2, 1, 2, 'D', 1, 10,  62),
(3, 1, 3, 'B', 0, 0,   45),
(4, 1, 4, 'B', 1, 10,  20),
(5, 1, 5, 'A', 0, 0,   30),
(6, 2, 1, 'C', 1, 10,  28),
(7, 2, 2, 'B', 0, 0,   55),
(8, 3, 5, 'B', 1, 10,  18);

INSERT INTO wrong_questions (id, user_id, question_id, total_attempts, is_mastered) VALUES
(1, 1, 3, 1, 0),
(2, 1, 5, 1, 0),
(3, 2, 2, 1, 0);

-- ==============================
-- 模块 4：面试答题框架
-- ==============================

INSERT INTO interview_frameworks (id, name, description, steps) VALUES
(1, 'STAR法则',
 '最通用的行为面试答题框架，适用于项目经历、问题解决类问题',
 '["S - Situation：描述当时所处的背景和情境","T - Task：说明需要完成的具体任务和目标","A - Action：阐述你采取的具体行动和思考过程","R - Result：展示取得的成果，尽量用数据量化"]'),
(2, '定义-原理-场景-实践',
 '适用于技术知识点阐述类面试题',
 '["定义：用一句话给出该技术的精确定义","原理：解释核心工作原理和关键机制","场景：列举典型应用场景和适用条件","实践：结合实际项目或生产环境说明使用经验"]');

-- ==============================
-- 模块 4：AI 面试记录
-- ==============================

INSERT INTO interview_records (id, user_id, resume_file_name, resume_text, duration_seconds, overall_score, rating, tech_depth, logic, breadth, adaptability, granularity) VALUES
(1, 1, '张三_Java后端_简历.pdf',
 '张三，清华大学计算机硕士，2段大厂实习经历，熟悉Java/Spring Boot/MySQL/Redis，参与过分布式秒杀系统设计',
 1845, 78, '良好', 7, 8, 7, 8, 6),
(2, 2, '李四_算法工程师_简历.pdf',
 '李四，浙江大学软件工程本科，1段AI相关实习，熟练Python/PyTorch，Kaggle竞赛Top 10%',
 1260, 62, '待提升', 6, 7, 5, 6, 5);

INSERT INTO interview_messages (id, record_id, sequence, role, content) VALUES
-- 张三的面试对话
(1,  1, 1, 'interviewer', '你好张三，欢迎参加今天的面试。我看到你的简历上提到了分布式秒杀系统，能详细介绍一下你在其中负责的部分吗？'),
(2,  1, 2, 'candidate',   '我主要负责秒杀模块的后端开发。我们团队需要支撑大促期间约10万QPS的瞬时流量，我使用Redis+Lua脚本实现了库存预扣减，避免超卖问题，同时通过RocketMQ异步下单来削峰填谷。'),
(3,  1, 3, 'interviewer', '不错。你提到了Redis+Lua，能说一下为什么选择Lua脚本而不是直接在Java代码里操作Redis吗？'),
(4,  1, 4, 'candidate',   '因为在高并发场景下，读库存、判断库存、扣减库存这三个操作如果不是原子的，就会出现超卖。Lua脚本在Redis服务端执行，天然保证了原子性。我们用EVALSHA预加载脚本，也减少了网络传输开销。'),
(5,  1, 5, 'interviewer', '好的。那如果Redis挂了怎么办？你考虑了哪些容灾方案？'),
(6,  1, 6, 'candidate',   '我们做了几层保障：第一层是Redis Cluster主从架构，主节点挂了自动切换；第二层是在应用层做了本地缓存+降级开关，极端情况下可以切换为基于数据库的限流模式；第三层是监控告警，P99延迟超过阈值会立即通知on-call。'),
(7,  1, 7, 'interviewer', '思路清晰。最后一个问题，你觉得这个系统还有哪些可以优化的地方？'),
(8,  1, 8, 'candidate',   '有两个方向：一是目前的热点数据识别是人工配置的，后续可以引入自动热点检测，在流量洪峰到来前提前预热缓存；二是下单链路可以进一步拆分，比如将库存扣减和订单创建解耦成独立微服务，各自独立扩缩容。'),

-- 李四的面试对话
(9,  2, 1, 'interviewer', '李四你好，请简单介绍一下你最近做的一个机器学习项目。'),
(10, 2, 2, 'candidate',   '我最近做的是一个文本情感分析项目。我们使用BERT-base模型在中文评论数据集上做fine-tune，最终在测试集上的F1达到了0.87。'),
(11, 2, 3, 'interviewer', '你提到了BERT，能说一下BERT的注意力机制和GPT有什么区别吗？'),
(12, 2, 4, 'candidate',   'BERT使用的是双向自注意力，可以看到上下文两个方向的信息，所以适合理解类任务。GPT是单向的，只能看到上文，主要用于生成任务。'),
(13, 2, 5, 'interviewer', '你的F1达到0.87，有分析过错误案例主要是什么类型吗？'),
(14, 2, 6, 'candidate',   '这个...我主要关注了整体指标，没有深入分析错误案例的分布情况。');

-- ==============================
-- 模块 4：简历草稿
-- ==============================

INSERT INTO resume_drafts (id, user_id, version, status) VALUES
(1, 1, 'V2.3', 'draft'),
(2, 3, 'V1.0', 'draft');

INSERT INTO resume_sections (id, draft_id, section_type, star_s, star_t, star_a, star_r, original_text, optimized_text, risk_flags, order_index) VALUES
(1, 1, 'project', '校园秒杀活动场景，原有系统无法支撑瞬时5000+ QPS冲击，导致数据库宕机及超卖现象',
 '重构秒杀模块，确保高并发下数据一致性，核心链路响应时间降至100ms以内',
 '1. 引入Redis+Lua脚本实现原子化库存扣减\n2. 使用RocketMQ异步下单削峰\n3. 搭建Redis Cluster主从+哨兵高可用\n4. 设计本地缓存降级方案',
 '最终支撑了高峰期6k QPS，响应时间从450ms降至85ms，订单数据零差错，系统可用性99.99%',
 '我负责了一个高并发秒杀系统的后端开发，性能很好',
 '主导高并发秒杀系统后端重构：通过Redis+Lua原子化库存扣减+RocketMQ异步削峰方案，将核心链路响应时间由450ms压降至85ms（↓81%），支撑高峰期6k QPS，确保订单零差错，系统可用性达99.99%。',
 NULL, 0),

(2, 1, 'project', '电商平台订单管理模块，需要对订单进行复杂的多维查询和统计分析',
 '实现高效的订单查询和统计功能',
 '1. 使用Elasticsearch构建订单全文索引，支撑多维组合查询\n2. 通过Canal监听binlog实时同步MySQL→ES\n3. 大数据量统计使用ClickHouse预聚合',
 '复杂查询响应时间从3s降至200ms，统计报表生成从分钟级降至秒级',
 '参与了订单模块的优化工作，改进了查询速度',
 '通过ES+ClickHouse重构订单查询链路，Canal实时同步保障数据一致性，复杂多维查询响应从3s降至200ms（↓93%），统计报表秒级出数。',
 NULL, 1),

(3, 2, 'project', '校创项目"校园二手交易小程序"前端开发',
 '独立完成小程序全部前端页面和交互逻辑',
 '1. 使用uni-app框架跨端开发\n2. 封装通用组件库（图片懒加载、上拉加载、虚拟列表）\n3. 接入微信支付SDK',
 '小程序上线3个月注册用户2000+，日均交易笔数50+，用户留存率35%',
 '做了一个二手交易小程序的前端',
 '独立完成校园二手交易小程序前端全栈开发（uni-app），通过虚拟列表优化长列表性能、图片懒加载减少首屏耗时，上线3月注册2000+用户，日均交易50+笔，留存率35%。',
 NULL, 0);

-- ==============================
-- 模块 5：成长指标
-- ==============================

INSERT INTO growth_metrics (id, user_id, metric_type, metric_value, recorded_at) VALUES
-- 张三的能力成长数据（过去6周，每周一条）
(1,  1, 'tech_basic',        55, '2026-03-30'),
(2,  1, 'tech_basic',        58, '2026-04-06'),
(3,  1, 'tech_basic',        61, '2026-04-13'),
(4,  1, 'tech_basic',        65, '2026-04-20'),
(5,  1, 'tech_basic',        68, '2026-04-27'),
(6,  1, 'tech_basic',        72, '2026-05-04'),
(7,  1, 'interview_express', 42, '2026-03-30'),
(8,  1, 'interview_express', 45, '2026-04-06'),
(9,  1, 'interview_express', 50, '2026-04-13'),
(10, 1, 'interview_express', 55, '2026-04-20'),
(11, 1, 'interview_express', 60, '2026-04-27'),
(12, 1, 'interview_express', 65, '2026-05-04'),
(13, 1, 'resume_score',      48, '2026-03-30'),
(14, 1, 'resume_score',      52, '2026-04-13'),
(15, 1, 'resume_score',      58, '2026-04-27'),
(16, 1, 'resume_score',      68, '2026-05-04'),

-- 李四的能力成长数据
(17, 2, 'tech_basic',        48, '2026-03-30'),
(18, 2, 'tech_basic',        50, '2026-04-06'),
(19, 2, 'tech_basic',        52, '2026-04-13'),
(20, 2, 'tech_basic',        55, '2026-04-20'),
(21, 2, 'tech_basic',        57, '2026-04-27'),
(22, 2, 'tech_basic',        60, '2026-05-04'),
(23, 2, 'interview_express', 35, '2026-03-30'),
(24, 2, 'interview_express', 38, '2026-04-13'),
(25, 2, 'interview_express', 42, '2026-04-27'),
(26, 2, 'interview_express', 46, '2026-05-04'),

-- 王五的能力成长数据
(27, 3, 'tech_basic',        65, '2026-04-06'),
(28, 3, 'tech_basic',        68, '2026-04-20'),
(29, 3, 'tech_basic',        72, '2026-05-04'),
(30, 3, 'resume_score',      55, '2026-04-13'),
(31, 3, 'resume_score',      62, '2026-05-04');

-- ==============================
-- 重置自增序列，避免ID冲突
-- ==============================

-- (MySQL会自增，插入时指定了ID则从最大ID+1继续)
