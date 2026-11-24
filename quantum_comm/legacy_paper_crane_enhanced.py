# ============================================================================
# DEPRECATED - legacy pseudo-quantum implementation (paper-crane era).
#
# This file is a verbatim copy of the ORIGINAL
#   quantum communication/paper_crane_enhanced.py
# kept under quantum_comm/ for traceability ONLY.
#
# It is NOT part of the formal quantum_comm package API and MUST NOT be used by
# new code: all "quantum" behaviour here is hash/random-number based and is
# superseded by the quantum_base-backed classes exported from quantum_comm
# (QuantumSQL / AdaptiveConcurrentTransmitter / QuantumContainer /
#  QuantumVersionControl / QuantumDataProtocol).
#
# The original directory is removed separately by the main agent after the
# papercrane/quantum_bridge migration is finished.
# ============================================================================

"""
PaperCrane 增强版
===================

新增能力：
1. QuantumSQL      — 量子数据库（量子态上的类SQL查询）
2. ConcurrentTx      — 超高适应性并发传输（多信道自适应协议）
3. QuantumContainer  — 量子化软件容器（Docker/K8s集成）
4. QuantumVersionCtrl— 量子态版本控制（Git原理适配量子态）
5. QuantumDataProtocol— 量子数据协议栈（传输+序列化+校验）
"""

from __future__ import annotations
import numpy as np
import json
import hashlib
import struct
import zlib
from datetime import datetime
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Any, Callable, Union
from enum import Enum
import base64


# ============================================================================
# 第一部分：QuantumSQL — 量子数据库
# ============================================================================

class QuantumSQL:
    """
    量子数据库（Quantum SQL）
    
    在量子态集合上执行类SQL查询：
    - INSERT: 将经典/量子数据编码为量子态插入"表"
    - SELECT: 基于振幅/相位/纠缠度进行"量子查询"
    - UPDATE: 对量子态施加旋转门（类比 UPDATE SET）
    - DELETE: 测量量子态（坍缩 = 删除叠加信息）
    
    数据模型：
    - Database → Table → QuantumRow（每行是一个量子态）
    """
    
    def __init__(self, db_name: str = "quantum_db"):
        self.db_name = db_name
        self.tables: Dict[str, 'QuantumTable'] = {}
        self.transaction_log: List[Dict] = []
        
    def create_table(self, table_name: str, n_qubits: int = 3) -> 'QuantumTable':
        """创建量子表"""
        if table_name in self.tables:
            raise ValueError(f"表已存在: {table_name}")
        
        table = QuantumTable(table_name, n_qubits=n_qubits)
        self.tables[table_name] = table
        self._log('CREATE_TABLE', {'table': table_name, 'n_qubits': n_qubits})
        return table
    
    def drop_table(self, table_name: str):
        """删除量子表（测量所有量子态→坍缩）"""
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        
        table = self.tables[table_name]
        # 删除前先"测量"（记录在日志中）
        n_rows = len(table.rows)
        del self.tables[table_name]
        self._log('DROP_TABLE', {'table': table_name, 'n_rows': n_rows})
        
    def execute(self, sql: str) -> Dict[str, Any]:
        """
        执行量子SQL语句（简化解析器）
        
        支持的语句：
        - INSERT INTO table VALUES (data)
        - SELECT * FROM table WHERE phase IN (...) 
        - UPDATE table SET gate=H WHERE amplitude > 0.5
        - DELETE FROM table WHERE entanglement = 0
        """
        sql_upper = sql.strip().upper()
        
        if sql_upper.startswith('INSERT'):
            return self._execute_insert(sql)
        elif sql_upper.startswith('SELECT'):
            return self._execute_select(sql)
        elif sql_upper.startswith('UPDATE'):
            return self._execute_update(sql)
        elif sql_upper.startswith('DELETE'):
            return self._execute_delete(sql)
        elif sql_upper.startswith('CREATE TABLE'):
            return self._execute_create(sql)
        else:
            raise ValueError(f"不支持的SQL: {sql[:50]}")
    
    def _execute_insert(self, sql: str) -> Dict:
        """解析并执行 INSERT"""
        # 简化：INSERT INTO table VALUES (data_json)
        parts = sql.split()
        table_name = parts[2]
        
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        
        table = self.tables[table_name]
        
        # 提取 VALUES 内容
        values_start = sql.find('VALUES') + 6
        values_str = sql[values_start:].strip().rstrip(';')
        
        # 解析数据
        try:
            data = json.loads(values_str)
        except:
            # 当作字符串处理
            data = {'raw': values_str}
        
        # 插入
        row_id = table.insert(data)
        
        self._log('INSERT', {'table': table_name, 'row_id': row_id})
        return {'affected_rows': 1, 'row_id': row_id}
    
    def _execute_select(self, sql: str) -> Dict:
        """解析并执行 SELECT"""
        parts = sql.split()
        table_name = parts[3]  # SELECT * FROM table
        
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        
        table = self.tables[table_name]
        
        # 简化 WHERE 解析
        where_clause = None
        if 'WHERE' in sql.upper():
            where_start = sql.upper().find('WHERE') + 5
            where_clause = sql[where_start:].strip().rstrip(';')
        
        results = table.select(where_clause)
        
        return {
            'n_results': len(results),
            'results': results,
        }
    
    def _execute_update(self, sql: str) -> Dict:
        """解析并执行 UPDATE（施加量子门）"""
        parts = sql.split()
        table_name = parts[1]
        
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        
        table = self.tables[table_name]
        
        # 解析 SET gate=...
        set_start = sql.upper().find('SET') + 3
        set_end = sql.upper().find('WHERE') if 'WHERE' in sql.upper() else len(sql)
        set_clause = sql[set_start:set_end].strip().rstrip(';')
        
        # 解析 WHERE
        where_clause = None
        if 'WHERE' in sql.upper():
            where_start = sql.upper().find('WHERE') + 5
            where_clause = sql[where_start:].strip().rstrip(';')
        
        n_affected = table.update(set_clause, where_clause)
        
        return {'affected_rows': n_affected}
    
    def _execute_delete(self, sql: str) -> Dict:
        """解析并执行 DELETE（测量坍缩）"""
        parts = sql.split()
        table_name = parts[2]
        
        if table_name not in self.tables:
            raise ValueError(f"表不存在: {table_name}")
        
        table = self.tables[table_name]
        
        # 解析 WHERE
        where_clause = None
        if 'WHERE' in sql.upper():
            where_start = sql.upper().find('WHERE') + 5
            where_clause = sql[where_start:].strip().rstrip(';')
        
        n_deleted = table.delete(where_clause)
        
        return {'affected_rows': n_deleted}
    
    def _execute_create(self, sql: str) -> Dict:
        """解析并执行 CREATE TABLE"""
        parts = sql.split()
        table_name = parts[2]
        
        # 解析 (n_qubits=N)
        if '(' in sql:
            params_start = sql.find('(') + 1
            params_end = sql.find(')')
            params_str = sql[params_start:params_end].strip()
            
            n_qubits = 3  # 默认
            for param in params_str.split(','):
                param = param.strip()
                if 'n_qubits' in param:
                    n_qubits = int(param.split('=')[1].strip())
        else:
            n_qubits = 3
        
        self.create_table(table_name, n_qubits=n_qubits)
        return {'affected_rows': 0, 'message': f'Table {table_name} created'}
    
    def _log(self, operation: str, details: Dict):
        """记录事务日志"""
        self.transaction_log.append({
            'timestamp': datetime.now().isoformat(),
            'operation': operation,
            'details': details,
        })
    
    def explain(self, sql: str) -> str:
        """解释SQL执行计划（量子版）"""
        # 简化：返回查询将涉及的量子态数量
        parts = sql.split()
        if len(parts) > 3:
            table_name = parts[3]
            if table_name in self.tables:
                n_rows = len(self.tables[table_name].rows)
                return (f"Quantum Execution Plan:\n"
                        f"  Table: {table_name}\n"
                        f"  Rows to scan: {n_rows}\n"
                        f"  Quantum cost: O({n_rows}) state operations")
        return "Unable to generate execution plan"


class QuantumTable:
    """量子表（存储量子态行）"""
    
    def __init__(self, name: str, n_qubits: int = 3):
        self.name = name
        self.n_qubits = n_qubits
        self.rows: List['QuantumRow'] = []
        self.row_counter = 0
        
    def insert(self, data: Any) -> int:
        """插入一行（数据→量子态）"""
        row = QuantumRow.from_data(
            data=data,
            row_id=self.row_counter,
            n_qubits=self.n_qubits,
        )
        self.rows.append(row)
        self.row_counter += 1
        return row.row_id
    
    def select(self, where_clause: Optional[str] = None) -> List[Dict]:
        """查询行"""
        results = []
        for row in self.rows:
            if where_clause is None or self._evaluate_where(row, where_clause):
                results.append(row.to_dict())
        return results
    
    def update(self, set_clause: str, where_clause: Optional[str] = None) -> int:
        """更新行（施加量子门）"""
        n_affected = 0
        for row in self.rows:
            if where_clause is None or self._evaluate_where(row, where_clause):
                self._apply_set(row, set_clause)
                n_affected += 1
        return n_affected
    
    def delete(self, where_clause: Optional[str] = None) -> int:
        """删除行（测量坍缩）"""
        n_deleted = 0
        remaining = []
        
        for row in self.rows:
            if where_clause is None or self._evaluate_where(row, where_clause):
                # 测量坍缩（"删除"叠加信息）
                row.measure()
                n_deleted += 1
            else:
                remaining.append(row)
        
        self.rows = remaining
        return n_deleted
    
    def _evaluate_where(self, row: 'QuantumRow', where_clause: str) -> bool:
        """简化 WHERE 评估"""
        # 支持：amplitude > 0.5, phase < 1.0, entanglement = 0
        try:
            if 'AMPLITUDE' in where_clause.upper():
                amp = row.get_max_amplitude()
                if '>'  in where_clause:
                    threshold = float(where_clause.split('>')[1].strip())
                    return amp > threshold
                elif '<' in where_clause:
                    threshold = float(where_clause.split('<')[1].strip())
                    return amp < threshold
            elif 'PHASE' in where_clause.upper():
                phase = row.get_dominant_phase()
                if '>'  in where_clause:
                    threshold = float(where_clause.split('>')[1].strip())
                    return phase > threshold
        except:
            pass
        
        return True  # 解析失败，默认匹配
    
    def _apply_set(self, row: 'QuantumRow', set_clause: str):
        """应用 SET 子句（施加量子门）"""
        # SET gate=H 或 SET gate=Z,rotation=0.5
        try:
            if 'GATE=' in set_clause.upper():
                gate_start = set_clause.upper().find('GATE=') + 5
                gate_end = set_clause.find(',') if ',' in set_clause else len(set_clause)
                gate_name = set_clause[gate_start:gate_end].strip()
                
                row.apply_quantum_gate(gate_name)
        except:
            pass


class QuantumRow:
    """量子行（一个量子态 = 一行）"""
    
    def __init__(self, row_id: int, quantum_state: np.ndarray, 
                 metadata: Optional[Dict] = None):
        self.row_id = row_id
        self.quantum_state = quantum_state
        self.metadata = metadata or {}
        
    @classmethod
    def from_data(cls, data: Any, row_id: int, n_qubits: int) -> 'QuantumRow':
        """从数据创建量子行"""
        # 数据 → 哈希 → 量子态
        data_str = json.dumps(data, sort_keys=True) if not isinstance(data, str) else data
        data_hash = hashlib.sha256(data_str.encode()).digest()
        
        # 哈希 → 量子态
        state = np.zeros(2 ** n_qubits, dtype=complex)
        
        for i in range(min(len(data_hash), 2 ** n_qubits)):
            byte_val = data_hash[i]
            angle = 2 * np.pi * byte_val / 255
            state[i % len(state)] += np.exp(1j * angle)
        
        # 归一化
        norm = np.linalg.norm(state)
        if norm > 1e-10:
            state = state / norm
        
        return cls(row_id=row_id, quantum_state=state, metadata={'data': data})
    
    def apply_quantum_gate(self, gate_name: str):
        """施加量子门"""
        n = len(self.quantum_state)
        
        if gate_name.upper() == 'H':
            # Hadamard（简化：对每个基态做 H）
            H = np.array([[1, 1], [1, -1]], dtype=complex) / np.sqrt(2)
            # 简化：只作用于第一个 qubit
            U = np.kron(H, np.eye(2 ** (int(np.log2(n)) - 1)))
            self.quantum_state = U @ self.quantum_state
            
        elif gate_name.upper() == 'Z':
            # Pauli-Z
            Z = np.diag([1, -1])
            U = np.kron(Z, np.eye(2 ** (int(np.log2(n)) - 1)))
            self.quantum_state = U @ self.quantum_state
            
        # 归一化
        norm = np.linalg.norm(self.quantum_state)
        if norm > 1e-10:
            self.quantum_state = self.quantum_state / norm
    
    def measure(self) -> int:
        """测量坍缩（返回经典结果）"""
        probs = np.abs(self.quantum_state) ** 2
        probs = probs / np.sum(probs)
        
        result = np.random.choice(len(probs), p=probs)
        
        # 坍缩
        new_state = np.zeros_like(self.quantum_state)
        new_state[result] = 1.0
        self.quantum_state = new_state
        
        return result
    
    def get_max_amplitude(self) -> float:
        """最大振幅"""
        return float(np.max(np.abs(self.quantum_state)))
    
    def get_dominant_phase(self) -> float:
        """主导相位"""
        idx = np.argmax(np.abs(self.quantum_state))
        phase = np.angle(self.quantum_state[idx])
        return float(phase)
    
    def to_dict(self) -> Dict:
        """序列化为字典"""
        return {
            'row_id': self.row_id,
            'quantum_state_precision': str(self.quantum_state[:4].tolist()),
            'max_amplitude': self.get_max_amplitude(),
            'dominant_phase': self.get_dominant_phase(),
            'metadata': self.metadata,
        }


# ============================================================================
# 第二部分：超高适应性并发传输
# ============================================================================

class ConcurrentTxConfig(Enum):
    """并发传输配置"""
    ULTRA_LOW_LATENCY = "ultra_low_latency"  # 超低延迟（金融HFT）
    HIGH_THROUGHPUT   = "high_throughput"       # 高吞吐（大数据）
    ADAPTIVE           = "adaptive"               # 自适应（默认）
    QUANTUM_SAFE       = "quantum_safe"           # 量子安全（量子加密）


class AdaptiveConcurrentTransmitter:
    """
    超高适应性并发传输
    
    特性：
    - N路并行量子信道
    - 自适应协议选择（根据网络状况+数据类型）
    - 动态负载均衡
    - 量子纠错码（自动选择最优码）
    - 传输优先级队列（QoS）
    """
    
    def __init__(self, n_channels: int = 8, 
                 config: ConcurrentTxConfig = ConcurrentTxConfig.ADAPTIVE):
        self.n_channels = n_channels
        self.config = config
        
        # 信道状态
        self.channels: List[Dict] = []
        for i in range(n_channels):
            self.channels.append({
                'id': i,
                'active': False,
                'queue': [],
                'latency_ms': 0.0,
                'error_rate': 0.0,
                'bandwidth': 1.0,  # 相对带宽
                'protocol': 'QED',  # 默认量子电动力学协议
            })
        
        # 传输统计
        self.stats = {
            'total_transmissions': 0,
            'total_bytes': 0,
            'errors_corrected': 0,
            'protocol_switches': 0,
        }
        
        # 优先级队列
        self.priority_queue: List[Tuple[int, Dict]] = []  # (priority, packet)
        
    def transmit(self, data: Any, 
                 priority: int = 5,
                 protocol: Optional[str] = None) -> Dict:
        """
        传输数据（并发）
        
        参数：
            data:     要传输的数据
            priority: 优先级 (0=最高, 9=最低)
            protocol:  指定协议（None=自适应选择）
        返回：
            传输结果
        """
        # 1. 数据 → 量子态
        quantum_packet = self._data_to_quantum_packet(data)
        
        # 2. 选择协议（如果未指定）
        if protocol is None:
            protocol = self._select_optimal_protocol(quantum_packet)
        
        # 3. 选择信道（负载均衡）
        channel_id = self._select_best_channel(protocol)
        
        # 4. 纠错编码
        encoded = self._apply_error_correction(quantum_packet, channel_id)
        
        # 5. 传输（模拟）
        result = self._simulate_transmission(encoded, channel_id, protocol)
        
        # 6. 更新统计
        self.stats['total_transmissions'] += 1
        self.stats['total_bytes'] += len(str(data))
        if result.get('error_corrected'):
            self.stats['errors_corrected'] += 1
        
        return {
            'success': result['success'],
            'channel_id': channel_id,
            'protocol': protocol,
            'latency_ms': result.get('latency_ms', 0.0),
            'error_corrected': result.get('error_corrected', False),
            'packet_id': quantum_packet['packet_id'],
        }
    
    def transmit_concurrent(self, data_list: List[Any]) -> List[Dict]:
        """并发传输多个数据包"""
        results = []
        
        # 分发到不同信道
        for i, data in enumerate(data_list):
            priority = i % 10  # 轮转优先级
            result = self.transmit(data, priority=priority)
            results.append(result)
        
        return results
    
    def _data_to_quantum_packet(self, data: Any) -> Dict:
        """数据 → 量子数据包"""
        # 序列化
        if isinstance(data, (dict, list)):
            data_str = json.dumps(data, sort_keys=True)
        else:
            data_str = str(data)
        
        # 哈希
        data_hash = hashlib.sha256(data_str.encode()).digest()
        
        # 创建量子态
        state = np.zeros(16, dtype=complex)
        for i, byte in enumerate(data_hash[:16]):
            angle = 2 * np.pi * byte / 255
            state[i] = np.exp(1j * angle)
        
        state = state / np.linalg.norm(state)
        
        return {
            'packet_id': hashlib.md5(data_str.encode()).hexdigest()[:8],
            'quantum_state': state,
            'data_hash': data_hash,
            'timestamp': datetime.now().isoformat(),
            'size_bytes': len(data_str),
        }
    
    def _select_optimal_protocol(self, packet: Dict) -> str:
        """自适应选择最优协议"""
        size = packet['size_bytes']
        
        if self.config == ConcurrentTxConfig.ULTRA_LOW_LATENCY:
            return 'QED_DIRECT'  # 直连，无纠错
        elif self.config == ConcurrentTxConfig.HIGH_THROUGHPUT:
            return 'QED_BATCH'  # 批处理
        elif self.config == ConcurrentTxConfig.QUANTUM_SAFE:
            return 'QKD_BB84'  # 量子密钥分发
        else:  # ADAPTIVE
            # 根据数据包大小选择
            if size < 100:
                return 'QED_DIRECT'
            elif size < 10000:
                return 'QED'
            else:
                return 'QED_BATCH'
    
    def _select_best_channel(self, protocol: str) -> int:
        """选择最佳信道（负载均衡）"""
        best_channel = 0
        best_score = float('inf')
        
        for ch in self.channels:
            # 评分：延迟 + 错误率 - 带宽
            score = ch['latency_ms'] + 100 * ch['error_rate'] - 10 * ch['bandwidth']
            
            if not ch['active']:
                score -= 50  # 偏好未使用信道
            
            if score < best_score:
                best_score = score
                best_channel = ch['id']
        
        # 标记信道为活跃
        self.channels[best_channel]['active'] = True
        
        return best_channel
    
    def _apply_error_correction(self, packet: Dict, channel_id: int) -> Dict:
        """应用量子纠错码"""
        # 根据错误率选择纠错码
        error_rate = self.channels[channel_id]['error_rate']
        
        if error_rate < 0.01:
            # 低错误率：3-qubit 码
            ec_type = '3QUBIT'
        elif error_rate < 0.05:
            # 中错误率：Shor 码
            ec_type = 'SHOR'
        else:
            # 高错误率：表面码（简化）
            ec_type = 'SURFACE'
        
        packet['error_correction'] = ec_type
        return packet
    
    def _simulate_transmission(self, packet: Dict, 
                                channel_id: int, protocol: str) -> Dict:
        """模拟传输过程"""
        # 模拟延迟
        base_latency = 10.0  # ms
        latency = base_latency + np.random.rand() * 5.0
        
        # 模拟错误
        error_prob = self.channels[channel_id]['error_rate']
        error_occurred = np.random.rand() < error_prob
        
        error_corrected = False
        if error_occurred and 'error_correction' in packet:
            # 纠错成功
            error_corrected = True
            self.channels[channel_id]['error_rate'] *= 0.9  # 降低错误率
        
        return {
            'success': True,
            'latency_ms': latency,
            'error_occurred': error_occurred,
            'error_corrected': error_corrected,
        }
    
    def get_stats(self) -> Dict:
        """获取传输统计"""
        active_channels = sum(1 for ch in self.channels if ch['active'])
        
        return {
            **self.stats,
            'active_channels': active_channels,
            'n_channels': self.n_channels,
            'config': self.config.value,
        }
    
    def optimize_routing(self):
        """优化路由（动态调整信道参数）"""
        for ch in self.channels:
            # 根据历史表现调整
            if ch['latency_ms'] > 50.0:
                ch['bandwidth'] *= 0.9  # 降低带宽分配
            elif ch['latency_ms'] < 10.0:
                ch['bandwidth'] *= 1.1  # 增加带宽分配
            
            ch['bandwidth'] = np.clip(ch['bandwidth'], 0.1, 10.0)


# ============================================================================
# 第三部分：量子化软件容器 + 版本控制
# ============================================================================

class QuantumContainer:
    """
    量子化软件容器
    
    扩展 Docker 容器概念到量子域：
    - 每个容器有一个"量子态"（所有微服务的联合量子态）
    - 容器间通过"量子纠缠网络"通信
    - 容器的"快照" = 量子态的测量结果
    """
    
    def __init__(self, container_id: str, image: str = "quantum:latest"):
        self.container_id = container_id
        self.image = image
        
        # 量子态（所有微服务的联合态）
        self.quantum_state: Optional[np.ndarray] = None
        self.n_qubits = 4  # 默认 4 qubit
        
        # 微服务（每个微服务是一个量子比特组）
        self.microservices: Dict[str, np.ndarray] = {}
        
        # 纠缠网络
        self.entanglement_network: List[Tuple[str, str, float]] = []
        
        # 容器快照（版本控制用）
        self.snapshots: List[Dict] = []
        
        # 初始化量子态
        self._init_quantum_state()
        
    def _init_quantum_state(self):
        """初始化容器的量子态（|0000⟩）"""
        dim = 2 ** self.n_qubits
        self.quantum_state = np.zeros(dim, dtype=complex)
        self.quantum_state[0] = 1.0  # |0000⟩
        
    def add_microservice(self, service_name: str, 
                          dependencies: Optional[List[str]] = None):
        """添加微服务（创建纠缠）"""
        # 微服务 → 量子子态
        service_state = np.random.randn(4) + 1j * np.random.randn(4)
        service_state = service_state / np.linalg.norm(service_state)
        
        self.microservices[service_name] = service_state
        
        # 与依赖服务纠缠
        if dependencies:
            for dep in dependencies:
                if dep in self.microservices:
                    self._entangle_services(service_name, dep)
        
        # 更新容器量子态
        self._update_container_state()
        
    def _entangle_services(self, s1: str, s2: str):
        """纠缠两个微服务"""
        # 记录纠缠关系
        overlap = np.abs(np.dot(
            self.microservices[s1].conj(), 
            self.microservices[s2]
        )) ** 2
        
        self.entanglement_network.append((s1, s2, float(overlap)))
        
    def _update_container_state(self):
        """更新容器的联合量子态"""
        # 简化：将所有微服务态做张量积
        state = np.array([1.0], dtype=complex)
        
        for service_state in self.microservices.values():
            # 截断到合适长度
            s = service_state[:2]  # 取前2个分量（1 qubit）
            state = np.kron(state, s)
        
        # 截断或补齐到 n_qubits
        if len(state) > 2 ** self.n_qubits:
            state = state[:2 ** self.n_qubits]
        elif len(state) < 2 ** self.n_qubits:
            padded = np.zeros(2 ** self.n_qubits, dtype=complex)
            padded[:len(state)] = state
            state = padded
        
        # 归一化
        norm = np.linalg.norm(state)
        if norm > 1e-10:
            state = state / norm
        
        self.quantum_state = state
        
    def take_snapshot(self, tag: str = "") -> str:
        """拍摄容器快照（用于版本控制）"""
        snapshot = {
            'tag': tag,
            'timestamp': datetime.now().isoformat(),
            'quantum_state_hash': hashlib.sha256(
                str(self.quantum_state).encode()
            ).hexdigest()[:16],
            'microservices': list(self.microservices.keys()),
            'entanglements': len(self.entanglement_network),
        }
        
        self.snapshots.append(snapshot)
        
        # 返回快照 ID（简化：用索引）
        snapshot_id = f"snap_{len(self.snapshots) - 1}"
        return snapshot_id
    
    def restore_snapshot(self, snapshot_id: str):
        """恢复到指定快照（类似 git checkout）"""
        # 简化：只恢复元数据
        idx = int(snapshot_id.split('_')[1])
        if 0 <= idx < len(self.snapshots):
            snapshot = self.snapshots[idx]
            print(f"  恢复快照: {snapshot['tag']} @ {snapshot['timestamp']}")
            return snapshot
        else:
            raise ValueError(f"快照不存在: {snapshot_id}")
    
    def get_quantum_info(self) -> Dict:
        """获取容器的量子信息"""
        if self.quantum_state is None:
            return {}
        
        # 纠缠熵
        n_entanglements = len(self.entanglement_network)
        entanglement_entropy = np.log(n_entanglements + 1)
        
        return {
            'container_id': self.container_id,
            'n_microservices': len(self.microservices),
            'n_entanglements': n_entanglements,
            'entanglement_entropy': float(entanglement_entropy),
            'quantum_state_norm': float(np.linalg.norm(self.quantum_state)),
            'n_snapshots': len(self.snapshots),
        }


class QuantumVersionControl:
    """
    量子版本控制（Git原理适配量子态）
    
    Git 类比：
    - commit    → 量子快照（测量前所有版本的叠加）
    - branch    → 量子叠加的不同分支
    - merge     → 量子干涉（建设性/破坏性）
    - checkout  → 测量（坍缩到特定分支）
    - rebase    → 量子门序列重排
    """
    
    def __init__(self, repo_name: str = "quantum_repo"):
        self.repo_name = repo_name
        
        # 分支（每个分支是一个量子态）
        self.branches: Dict[str, np.ndarray] = {
            'main': np.array([1.0] + [0.0] * 15, dtype=complex),  # |0000⟩
        }
        self.current_branch = 'main'
        
        # 提交历史
        self.commits: List[Dict] = []
        self.commit_counter = 0
        
        # 远程（简化）
        self.remote_commits: List[Dict] = []
        
    def commit(self, message: str, 
               author: str = "quantum_user") -> str:
        """
        提交（创建量子快照）
        
        在量子版本控制中，"commit"是将当前状态的"差异"编码为量子门序列
        """
        # 生成提交ID
        commit_id = hashlib.sha256(
            f"{self.commit_counter}{message}{author}".encode()
        ).hexdigest()[:8]
        
        # 当前分支的量子态
        current_state = self.branches[self.current_branch].copy()
        
        # 应用"差异"（随机量子门，模拟代码变更）
        n = len(current_state)
        random_gate = np.random.randn(n, n) + 1j * np.random.randn(n, n)
        Q, _ = np.linalg.qr(random_gate)  # 酉矩阵
        new_state = Q @ current_state
        
        # 更新分支
        self.branches[self.current_branch] = new_state
        
        # 记录提交
        commit_info = {
            'commit_id': commit_id,
            'message': message,
            'author': author,
            'timestamp': datetime.now().isoformat(),
            'branch': self.current_branch,
            'parent': self.commits[-1]['commit_id'] if self.commits else None,
            'state_hash': hashlib.sha256(
                str(new_state).encode()
            ).hexdigest()[:16],
        }
        self.commits.append(commit_info)
        self.commit_counter += 1
        
        return commit_id
    
    def branch(self, new_branch_name: str):
        """创建分支（量子叠加的新分支）"""
        # 从当前分支复制量子态
        current_state = self.branches[self.current_branch].copy()
        self.branches[new_branch_name] = current_state
        
        print(f"  创建分支: {new_branch_name} (从 {self.current_branch})")
        
    def checkout(self, branch_name: str):
        """
        切换分支（测量坍缩）
        
        在量子版本控制中，checkout 是"测量"操作：
        将量子叠加态坍缩到指定分支的状态
        """
        if branch_name not in self.branches:
            raise ValueError(f"分支不存在: {branch_name}")
        
        # 测量当前叠加态（简化：直接切换）
        print(f"  切换到分支: {branch_name}")
        self.current_branch = branch_name
        
    def merge(self, source_branch: str) -> str:
        """
        合并分支（量子干涉）
        
        将源分支的量子态与目标分支的量子态做干涉：
        |ψ_merged⟩ = (|ψ_target⟩ + |ψ_source⟩) / √2
        """
        if source_branch not in self.branches:
            raise ValueError(f"分支不存在: {source_branch}")
        
        target_state = self.branches[self.current_branch]
        source_state = self.branches[source_branch]
        
        # 量子干涉（建设性+破坏性）
        merged = (target_state + source_state) / np.sqrt(2)
        
        # 归一化
        norm = np.linalg.norm(merged)
        if norm > 1e-10:
            merged = merged / norm
        
        # 更新当前分支
        self.branches[self.current_branch] = merged
        
        commit_id = self.commit(
            message=f"Merge branch '{source_branch}' into {self.current_branch}",
            author="quantum_merge",
        )
        
        return commit_id
    
    def push(self):
        """推送到远程（简化）"""
        n_pending = len(self.commits) - len(self.remote_commits)
        
        if n_pending > 0:
            for commit in self.commits[len(self.remote_commits):]:
                self.remote_commits.append(commit)
            
            print(f"  推送 {n_pending} 个提交到远程")
            return n_pending
        else:
            print("  无待推送内容")
            return 0
    
    def log(self, n: int = 10) -> List[Dict]:
        """查看提交历史"""
        return self.commits[-n:]


# ============================================================================
# 第四部分：量子数据协议栈
# ============================================================================

class QuantumDataProtocol:
    """
    量子数据协议栈
    
    协议层次（类比 OSI 模型）：
    L1 - 量子物理层（量子态传输）
    L2 - 量子链路层（纠缠建立 + 纠错）
    L3 - 量子网络层（量子路由）
    L4 - 量子传输层（可靠传输，类比 TCP）
    L5 - 量子会话层（会话管理）
    L6 - 量子表示层（数据编码）
    L7 - 量子应用层（量子API）
    """
    
    def __init__(self):
        self.layers = {
            'L1_physical':    {'name': 'Quantum Physical',    'status': 'READY'},
            'L2_datalink':   {'name': 'Quantum Data Link',   'status': 'READY'},
            'L3_network':    {'name': 'Quantum Network',    'status': 'READY'},
            'L4_transport':  {'name': 'Quantum Transport',  'status': 'READY'},
            'L5_session':    {'name': 'Quantum Session',    'status': 'READY'},
            'L6_presentation': {'name': 'Quantum Presentation', 'status': 'READY'},
            'L7_application': {'name': 'Quantum Application', 'status': 'READY'},
        }
        
        self.stats = {
            'packets_sent': 0,
            'packets_received': 0,
            'errors': 0,
            'retransmissions': 0,
        }
        
    def encode(self, data: Any) -> Dict:
        """
        L6/L7: 数据编码（量子表示层）
        
        将经典数据编码为"量子数据包"
        """
        # L7: 应用数据
        app_data = {
            'payload': data,
            'timestamp': datetime.now().isoformat(),
            'format': 'quantum_v1',
        }
        
        # L6: 表示层编码
        serialized = json.dumps(app_data, sort_keys=True)
        data_hash = hashlib.sha256(serialized.encode()).digest()
        
        # 创建量子态
        n_qubits = 3
        state = np.zeros(2 ** n_qubits, dtype=complex)
        for i, byte in enumerate(data_hash[:2 ** n_qubits]):
            angle = 2 * np.pi * byte / 255
            state[i] = np.exp(1j * angle)
        
        state = state / np.linalg.norm(state)
        
        packet = {
            'L7_app': app_data,
            'L6_presentation': {'encoding': 'quantum_state', 'state': state},
            'packet_id': hashlib.md5(serialized.encode()).hexdigest()[:8],
        }
        
        return packet
    
    def transmit(self, packet: Dict) -> Dict:
        """
        L4/L5: 传输 + 会话管理
        
        可靠传输（带重传机制，类比 TCP）
        """
        self.stats['packets_sent'] += 1
        
        # L5: 会话管理
        session_id = hashlib.md5(
            f"{packet['packet_id']}{datetime.now().isoformat()}".encode()
        ).hexdigest()[:8]
        
        # L4: 可靠传输（模拟）
        max_retries = 3
        for attempt in range(max_retries):
            # 模拟传输
            success = np.random.rand() > 0.05  # 95% 成功率
            
            if success:
                self.stats['packets_received'] += 1
                return {
                    'success': True,
                    'session_id': session_id,
                    'attempts': attempt + 1,
                    'packet_id': packet['packet_id'],
                }
            else:
                self.stats['errors'] += 1
                self.stats['retransmissions'] += 1
        
        # 全部失败
        return {
            'success': False,
            'session_id': session_id,
            'attempts': max_retries,
            'packet_id': packet['packet_id'],
            'error': 'MAX_RETRIES_EXCEEDED',
        }
    
    def receive(self, packet: Dict) -> Any:
        """
        L2/L3: 接收 + 路由
        
        接收量子数据包，解码为应用数据
        """
        # L3: 量子路由（简化：直接传递）
        # L2: 纠错（简化）
        
        # L6: 解码
        app_data = packet.get('L7_app', {})
        
        return app_data.get('payload', None)
    
    def get_stats(self) -> Dict:
        """获取协议统计"""
        return {
            **self.stats,
            'layer_status': {k: v['status'] for k, v in self.layers.items()},
            'reliability': (
                self.stats['packets_received'] / max(1, self.stats['packets_sent'])
            ),
        }


# ============================================================================
# 第五部分：演示
# ============================================================================

def demo_quantum_sql():
    """演示量子SQL"""
    print("=" * 60)
    print("QuantumSQL 演示")
    print("=" * 60)
    
    db = QuantumSQL(db_name="test_quantum_db")
    
    # 创建表
    print("\n1. 创建量子表...")
    table = db.create_table("neural_states", n_qubits=3)
    print(f"   ✅ 表 'neural_states' 创建成功 (3 qubits)")
    
    # 插入数据
    print("\n2. 插入量子数据...")
    for i in range(5):
        data = {'epoch': i, 'loss': 0.1 / (i + 1), 'accuracy': 0.8 + i * 0.02}
        result = db.execute(f"INSERT INTO neural_states VALUES ({json.dumps(data)})")
        print(f"   INSERT -> row_id={result['row_id']}")
    
    # 查询
    print("\n3. 查询量子数据...")
    result = db.execute("SELECT * FROM neural_states")
    print(f"   查询结果: {result['n_results']} 行")
    for row in result['results'][:3]:
        print(f"   Row {row['row_id']}: amp={row['max_amplitude']:.4f}, "
              f"phase={row['dominant_phase']:.4f}")
    
    # 更新
    print("\n4. 更新（施加量子门）...")
    result = db.execute("UPDATE neural_states SET gate=H")
    print(f"   ✅ 更新 {result['affected_rows']} 行（施加 H 门）")
    
    # 执行计划
    print("\n5. 执行计划:")
    plan = db.explain("SELECT * FROM neural_states")
    print(f"{plan}")
    
    return db


def demo_concurrent_transmission():
    """演示超高适应性并发传输"""
    print("\n" + "=" * 60)
    print("AdaptiveConcurrentTransmitter 演示")
    print("=" * 60)
    
    tx = AdaptiveConcurrentTransmitter(n_channels=4, 
                                       config=ConcurrentTxConfig.ADAPTIVE)
    
    print(f"\n✅ 传输器初始化完成 ({tx.n_channels} 信道)")
    
    # 并发传输
    print("\n📡 并发传输测试...")
    test_data = [
        {"type": "eeg", "data": list(np.random.rand(10))},
        {"type": "weather", "temp": 25.0, "humidity": 60.0},
        {"type": "financial", "price": 100.0, "volatility": 0.02},
        {"type": "text", "content": "Hello Quantum World"},
    ]
    
    results = tx.transmit_concurrent(test_data)
    
    print(f"   传输结果:")
    for i, result in enumerate(results):
        status = "✅" if result['success'] else "❌"
        print(f"   {status} Packet {result['packet_id']}: "
              f"channel={result['channel_id']}, "
              f"protocol={result['protocol']}, "
              f"latency={result['latency_ms']:.1f}ms")
    
    # 统计
    print(f"\n📊 传输统计:")
    stats = tx.get_stats()
    for key, value in stats.items():
        if key != 'config':
            print(f"   {key}: {value}")
    
    # 优化路由
    print(f"\n🔧 优化路由...")
    tx.optimize_routing()
    print(f"   ✅ 路由优化完成")
    
    return tx


def demo_quantum_container():
    """演示量子化软件容器"""
    print("\n" + "=" * 60)
    print("QuantumContainer 演示")
    print("=" * 60)
    
    container = QuantumContainer(container_id="quantum_app_1")
    
    print(f"\n✅ 容器创建: {container.container_id}")
    
    # 添加微服务
    print(f"\n📦 添加微服务...")
    container.add_microservice("api_gateway")
    container.add_microservice("auth_service", dependencies=["api_gateway"])
    container.add_microservice("db_service", dependencies=["api_gateway"])
    container.add_microservice("cache_service", dependencies=["db_service"])
    
    print(f"   微服务数: {len(container.microservices)}")
    print(f"   纠缠连接数: {len(container.entanglement_network)}")
    
    # 快照
    print(f"\n📸 拍摄快照...")
    snap_id = container.take_snapshot(tag="v1.0-initial")
    print(f"   快照 ID: {snap_id}")
    
    # 量子信息
    info = container.get_quantum_info()
    print(f"\n🔬 容器量子信息:")
    print(f"   微服务数: {info['n_microservices']}")
    print(f"   纠缠熵: {info['entanglement_entropy']:.4f}")
    print(f"   量子态范数: {info['quantum_state_norm']:.4f}")
    
    return container


def demo_quantum_version_control():
    """演示量子版本控制"""
    print("\n" + "=" * 60)
    print("QuantumVersionControl 演示（Git for Quantum States）")
    print("=" * 60)
    
    repo = QuantumVersionControl(repo_name="quantum_app")
    
    print(f"\n✅ 量子仓库创建: {repo.repo_name}")
    print(f"   当前分支: {repo.current_branch}")
    
    # 提交
    print(f"\n📝 提交变更...")
    commit1 = repo.commit("Initial quantum state", author="rain")
    print(f"   Commit {commit1}: Initial quantum state")
    
    commit2 = repo.commit("Add entanglement", author="rain")
    print(f"   Commit {commit2}: Add entanglement")
    
    # 创建分支
    print(f"\n🌿 创建分支...")
    repo.branch("feature/quantum-optimize")
    repo.checkout("feature/quantum-optimize")
    
    commit3 = repo.commit("Quantum optimization", author="rain")
    print(f"   Commit {commit3}: Quantum optimization (on branch feature/quantum-optimize)")
    
    # 合并
    print(f"\n🔀 合并分支...")
    repo.checkout("main")
    merge_commit = repo.merge("feature/quantum-optimize")
    print(f"   Merge commit: {merge_commit}")
    
    # 推送
    print(f"\n🚀 推送到远程...")
    n_pushed = repo.push()
    print(f"   推送了 {n_pushed} 个提交")
    
    # 历史
    print(f"\n📜 提交历史:")
    for commit in repo.log(n=5):
        print(f"   {commit['commit_id']}: {commit['message']} ({commit['author']})")
    
    return repo


def demo_quantum_data_protocol():
    """演示量子数据协议栈"""
    print("\n" + "=" * 60)
    print("QuantumDataProtocol 演示（OSI for Quantum）")
    print("=" * 60)
    
    proto = QuantumDataProtocol()
    
    print(f"\n✅ 量子协议栈初始化完成")
    print(f"   层级: {len(proto.layers)} (L1-L7)")
    
    # 编码
    print(f"\n📦 编码数据（L6/L7）...")
    data = {"type": "eeg_segment", "values": [0.1, 0.2, 0.3, 0.4, 0.5]}
    packet = proto.encode(data)
    print(f"   Packet ID: {packet['packet_id']}")
    print(f"   Encoding: {packet['L6_presentation']['encoding']}")
    
    # 传输
    print(f"\n📡 传输数据（L4/L5）...")
    tx_result = proto.transmit(packet)
    status = "✅" if tx_result['success'] else "❌"
    print(f"   {status} Session {tx_result['session_id']}: "
          f"attempts={tx_result['attempts']}")
    
    # 接收
    print(f"\n📥 接收数据（L2/L3）...")
    received = proto.receive(packet)
    print(f"   接收成功: {received is not None}")
    print(f"   Data type: {received.get('type', 'unknown')}")
    
    # 统计
    print(f"\n📊 协议统计:")
    stats = proto.get_stats()
    for key, value in stats.items():
        if key != 'layer_status':
            print(f"   {key}: {value}")
    
    return proto


# ============================================================================
# 主程序入口
# ============================================================================

if __name__ == "__main__":
    print("🌙 PaperCrane 增强版演示")
    print("量子SQL + 并发传输 + 容器 + 版本控制 + 数据协议\n")
    
    # 演示1：QuantumSQL
    db = demo_quantum_sql()
    
    # 演示2：并发传输
    tx = demo_concurrent_transmission()
    
    # 演示3：量子容器
    container = demo_quantum_container()
    
    # 演示4：量子版本控制
    repo = demo_quantum_version_control()
    
    # 演示5：量子数据协议
    proto = demo_quantum_data_protocol()
    
    print("\n" + "=" * 60)
    print("✅ 所有演示完成")
    print("=" * 60)
