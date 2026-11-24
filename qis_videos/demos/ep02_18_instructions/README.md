# 第 02 集: 18 条指令 — 演示脚本

## 演示 1: QOP 4 条 (5min)

### 文件
```qis
; demos/ep02_18_instructions/qop_demo.qs
LOAD  r0, =0x1234
LOAD  r1, =0x5678

; QQ: 量子四元运算
QQ    r2, r0, r1, 0x0001  ; r2 = 0x1234 * 0x5678 * 1 = 0x62320E60

; QFT: 量子傅里叶变换
QFT   r3, r0              ; r3 = QFT(0x1234) = 0x12344321 (模拟)

; QWT: 量子小波变换
QWT   r4, r0              ; r4 = (0x1234 ^ 0x091A) * 0x45 = 0x1234A1E8

; QENT: 量子纠缠
QENT  r5, r0, r1          ; r5 = 0x1234 ^ 0x5678 = 0x444C

PRINT r2
PRINT r3
PRINT r4
PRINT r5
HLT
```

### 讲解
- 4 条 QOP 指令覆盖 80% 量子算法
- 延迟: 3 / 8 / 6 / 2
- 应用: 量子模拟, 密码学, 信号处理

## 演示 2: WOP 4 条 (5min)

### 文件
```qis
; demos/ep02_18_instructions/wop_demo.qs
; 模拟 1D CNN 前向
LOAD  r0, =0x100         ; 输入
LOAD  r1, =0x002         ; 卷积核

WCONV r2, r0, r1, 0x03   ; 3-tap 卷积
WATT  r3, r2, 0x08       ; 注意力
WPOOL r4, r3, 0x02       ; 2x 池化
WNORM r5, r4             ; 归一化

PRINT r5
HLT
```

### 讲解
- WOP 4 条 = CNN 完整前向
- 延迟: 4 / 8 / 3 / 2

## 演示 3: MOP 4 条 (4min)

```qis
; demos/ep02_18_instructions/mop_demo.qs
; 8-expert MoE 路由
LOAD  r0, =0x1234        ; token id
MSP   r1, r0, 0x0F       ; 分片池 (mod 16)
MRT   r2, r1, 0xAB       ; 路由 (route = r1 % 8)
MAC   r3, r1, r2         ; 乘加
MMA   r4, r1, r2, 0x100  ; 矩阵乘加

PRINT r2
HLT
```

## 演示 4: TOP + SYS 6 条 (3min)

```qis
; demos/ep02_18_instructions/sys_demo.qs
LOAD  r0, =0xFF
TTC   r1, 0x10           ; 时序隧穿
QTM   r2, r0             ; 量子隧道矩阵
QTUNN r3, r0             ; 量子隧穿
BARRIER                   ; 屏障
NOP                       ; 空
HLT                       ; 停机
```

## 互动问题
> "如果你只能保留 3 条指令, 你会保留哪些? 为什么?"
> 暂停 5 秒, 让观众思考
