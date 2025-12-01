"""
논문용 고품질 그래프 생성 스크립트
Generates publication-quality graphs for backpropagation-based adaptive throttling research
"""

import csv
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from pathlib import Path
import numpy as np
from scipy import stats

# 한글 폰트 설정 (Windows)
plt.rcParams['font.family'] = 'Malgun Gothic'
plt.rcParams['axes.unicode_minus'] = False

# 논문 품질 설정 (심사 의견 반영: 범례 및 제목 크기 확대)
plt.rcParams['figure.dpi'] = 300
plt.rcParams['savefig.dpi'] = 300
plt.rcParams['font.size'] = 14
plt.rcParams['axes.labelsize'] = 15
plt.rcParams['axes.titlesize'] = 16
plt.rcParams['xtick.labelsize'] = 13
plt.rcParams['ytick.labelsize'] = 13
plt.rcParams['legend.fontsize'] = 14

def safe_int(value):
    """안전하게 정수로 변환 (소수점 값도 처리)"""
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return 0

def safe_float(value):
    """안전하게 실수로 변환"""
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0

def load_csv(filepath):
    """CSV 파일 로드"""
    data = []
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if safe_int(row['active_players']) > 0:  # 활성 샘플만
                data.append(row)
    return data

def load_multiple_experiments(file_pattern):
    """
    여러 실험 CSV 파일 로드
    Args:
        file_pattern: glob 패턴 (예: "logs/metrics_learning_OFF_*.csv")
    Returns:
        List of datasets (각 데이터셋은 load_csv 결과)
    """
    import glob
    files = sorted(glob.glob(file_pattern))
    if not files:
        raise FileNotFoundError(f"No files found matching pattern: {file_pattern}")

    print(f"Found {len(files)} experiment files:")
    datasets = []
    for f in files:
        print(f"  - {Path(f).name}")
        datasets.append(load_csv(f))
    return datasets

def align_time_series(datasets, start_time=0, end_time=None):
    """
    여러 실험의 시계열 데이터를 정렬 (elapsed_sec 기준)
    Args:
        datasets: List of datasets
        start_time: 시작 시간 (초) - 기본값 0 (처음부터)
        end_time: 종료 시간 (초) - None이면 끝까지 (모든 플레이어 연결 구간)
    Returns:
        aligned_data: {elapsed_sec: [row1, row2, row3, ...]}
    """
    aligned = {}

    for dataset in datasets:
        for row in dataset:
            elapsed = safe_int(row['elapsed_sec'])
            # Apply time filter if specified
            if elapsed < start_time:
                continue
            if end_time is not None and elapsed > end_time:
                continue

            if elapsed not in aligned:
                aligned[elapsed] = []
            aligned[elapsed].append(row)

    return aligned

def calculate_mean_std_timeseries(datasets, metric_name, start_time=0, end_time=None):
    """
    시계열 메트릭의 평균과 표준편차 계산
    Args:
        datasets: List of datasets
        metric_name: CSV 컬럼 이름
        start_time: 시작 시간 (기본값 0)
        end_time: 종료 시간 (None이면 끝까지)
    Returns:
        time_points, means, stds
    """
    aligned = align_time_series(datasets, start_time, end_time)

    time_points = sorted(aligned.keys())
    means = []
    stds = []

    for t in time_points:
        rows = aligned[t]
        try:
            values = [float(row[metric_name]) for row in rows if metric_name in row]
            if values:
                means.append(np.mean(values))
                stds.append(np.std(values, ddof=1) if len(values) > 1 else 0)
            else:
                means.append(np.nan)
                stds.append(np.nan)
        except (ValueError, KeyError):
            means.append(np.nan)
            stds.append(np.nan)

    return np.array(time_points), np.array(means), np.array(stds)

def calculate_aggregate_stats(datasets, metric_name, start_time=0, end_time=None):
    """
    전체 기간에 대한 통합 통계 계산
    Args:
        datasets: List of datasets
        metric_name: CSV 컬럼 이름
        start_time: 시작 시간 (기본값 0)
        end_time: 종료 시간 (None이면 끝까지 - 모든 플레이어 연결 구간)
    Returns:
        mean, std, min, max, p95
    """
    all_values = []
    for dataset in datasets:
        for row in dataset:
            elapsed = safe_int(row['elapsed_sec'])
            if elapsed < start_time:
                continue
            if end_time is not None and elapsed > end_time:
                continue
            try:
                all_values.append(float(row[metric_name]))
            except (ValueError, KeyError):
                pass

    if not all_values:
        return 0, 0, 0, 0, 0

    return (
        np.mean(all_values),
        np.std(all_values, ddof=1),
        np.min(all_values),
        np.max(all_values),
        np.percentile(all_values, 95)
    )

def calculate_statistical_significance(datasets_off, datasets_on, metric_name, start_time=0, end_time=None):
    """
    통계적 유의성 검증 (t-test 및 effect size)
    Args:
        datasets_off: Learning OFF 데이터셋 리스트
        datasets_on: Learning ON 데이터셋 리스트
        metric_name: CSV 컬럼 이름
        start_time: 시작 시간 (기본값 0)
        end_time: 종료 시간 (None이면 끝까지 - 모든 플레이어 연결 구간)
    Returns:
        t_stat, p_value, cohens_d, significance_str
    """
    # 모든 데이터 수집
    all_off = []
    all_on = []

    for dataset in datasets_off:
        for row in dataset:
            elapsed = safe_int(row['elapsed_sec'])
            if elapsed < start_time:
                continue
            if end_time is not None and elapsed > end_time:
                continue
            try:
                all_off.append(float(row[metric_name]))
            except (ValueError, KeyError):
                pass

    for dataset in datasets_on:
        for row in dataset:
            elapsed = safe_int(row['elapsed_sec'])
            if elapsed < start_time:
                continue
            if end_time is not None and elapsed > end_time:
                continue
            try:
                all_on.append(float(row[metric_name]))
            except (ValueError, KeyError):
                pass

    if not all_off or not all_on:
        return 0, 1.0, 0, 'ns'

    # Independent samples t-test
    t_stat, p_value = stats.ttest_ind(all_off, all_on)

    # Effect size (Cohen's d)
    mean_diff = np.mean(all_on) - np.mean(all_off)
    pooled_std = np.sqrt((np.var(all_off, ddof=1) + np.var(all_on, ddof=1)) / 2)
    cohens_d = mean_diff / pooled_std if pooled_std > 0 else 0

    # Significance level
    if p_value < 0.001:
        significance_str = '***'
    elif p_value < 0.01:
        significance_str = '**'
    elif p_value < 0.05:
        significance_str = '*'
    else:
        significance_str = 'ns'

    return t_stat, p_value, cohens_d, significance_str

def add_significance_annotation(ax, datasets_off, datasets_on, metric_name,
                               start_time=0, end_time=None, position='upper right'):
    """
    그래프에 통계적 유의성 정보 추가
    Args:
        ax: matplotlib axis
        datasets_off, datasets_on: 데이터셋
        metric_name: 메트릭 이름
        start_time: 시작 시간 (기본값 0)
        end_time: 종료 시간 (None이면 끝까지)
        position: 텍스트 위치 ('upper right', 'lower right', 등)
    """
    t_stat, p_value, cohens_d, sig_str = calculate_statistical_significance(
        datasets_off, datasets_on, metric_name, start_time, end_time)

    # 위치 매핑
    position_coords = {
        'upper right': (0.98, 0.98),
        'upper left': (0.02, 0.98),
        'lower right': (0.98, 0.02),
        'lower left': (0.02, 0.02),
    }
    x, y = position_coords.get(position, (0.98, 0.98))

    # 수평/수직 정렬
    if 'right' in position:
        ha = 'right'
    else:
        ha = 'left'

    if 'upper' in position:
        va = 'top'
    else:
        va = 'bottom'

    # 효과 크기 해석
    if abs(cohens_d) < 0.2:
        effect_str = 'small'
    elif abs(cohens_d) < 0.8:
        effect_str = 'medium'
    else:
        effect_str = 'large'

    # p-value 표시 형식
    if p_value < 0.001:
        p_str = 'p < 0.001'
    else:
        p_str = f'p = {p_value:.4f}'

    # 텍스트 생성
    stats_text = f'{p_str} {sig_str}\n'
    stats_text += f"Cohen's d = {cohens_d:.3f}\n"
    stats_text += f'({effect_str} effect)'

    # 그래프에 추가
    ax.text(x, y, stats_text,
            transform=ax.transAxes,
            ha=ha, va=va,
            fontsize=8,
            bbox=dict(boxstyle='round,pad=0.5',
                     facecolor='lightyellow',
                     edgecolor='gray',
                     alpha=0.8))

def create_output_dir():
    """출력 디렉토리 생성"""
    output_dir = Path("paper_graphs")
    output_dir.mkdir(exist_ok=True)
    return output_dir

def plot_cpu_comparison(datasets_off, datasets_on, output_dir):
    """Figure 1: CPU 사용량 시계열 비교 (다중 실험 평균 + 신뢰구간)"""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    # Learning OFF - 다중 실험 평균 + 신뢰구간 (full timeline for visualization)
    time_off, mean_cpu_off, std_cpu_off = calculate_mean_std_timeseries(datasets_off, 'cpu_time_ms')

    ax1.plot(time_off, mean_cpu_off, color='#d62728', linewidth=1.5, alpha=0.9, label=f'Without Learning (n={len(datasets_off)})')
    ax1.fill_between(time_off, mean_cpu_off - std_cpu_off, mean_cpu_off + std_cpu_off,
                     alpha=0.2, color='#d62728', label='±1 Std Dev')
    ax1.axhline(y=5000, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='Moderate Spike (5000ms)')
    ax1.axhline(y=6000, color='red', linestyle='--', linewidth=1, alpha=0.6, label='Severe Spike (6000ms)')
    ax1.set_ylabel('CPU Time (ms/sec)')
    ax1.set_title('(a) Learning OFF: High CPU usage with frequent spikes')
    ax1.legend(loc='upper right')
    ax1.grid(True, alpha=0.3)
    ax1.set_ylim(0, 7500)

    # Learning ON - 다중 실험 평균 + 신뢰구간 (full timeline for visualization)
    time_on, mean_cpu_on, std_cpu_on = calculate_mean_std_timeseries(datasets_on, 'cpu_time_ms')

    ax2.plot(time_on, mean_cpu_on, color='#2ca02c', linewidth=1.5, alpha=0.9, label=f'With Learning (n={len(datasets_on)})')
    ax2.fill_between(time_on, mean_cpu_on - std_cpu_on, mean_cpu_on + std_cpu_on,
                     alpha=0.2, color='#2ca02c', label='±1 Std Dev')
    ax2.axhline(y=5000, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='Moderate Spike (5000ms)')
    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('CPU Time (ms/sec)')
    ax2.set_title('(b) Learning ON: Stable CPU usage without spikes')
    ax2.legend(loc='upper right')
    ax2.grid(True, alpha=0.3)
    ax2.set_ylim(0, 7500)

    # 통계 정보 추가 (전체 플레이어 연결 구간)
    mean_off_overall, std_off_overall, _, _, p95_off = calculate_aggregate_stats(datasets_off, 'cpu_time_ms')
    mean_on_overall, std_on_overall, _, _, p95_on = calculate_aggregate_stats(datasets_on, 'cpu_time_ms')

    # 통계적 유의성 검증 (전체 플레이어 연결 구간)
    t_stat, p_value, cohens_d, sig_str = calculate_statistical_significance(
        datasets_off, datasets_on, 'cpu_time_ms')

    # 효과 크기 해석
    if abs(cohens_d) < 0.2:
        effect_str = 'small'
    elif abs(cohens_d) < 0.8:
        effect_str = 'medium'
    else:
        effect_str = 'large'

    # p-value 표시 형식
    if p_value < 0.001:
        p_str = 'p < 0.001'
    else:
        p_str = f'p = {p_value:.4f}'

    stats_text = f'Overall Stats (after 300s):\n'
    stats_text += f'OFF: μ={mean_off_overall:.0f}±{std_off_overall:.0f}ms, P95={p95_off:.0f}ms\n'
    stats_text += f'ON:  μ={mean_on_overall:.0f}±{std_on_overall:.0f}ms, P95={p95_on:.0f}ms\n'
    stats_text += f'\nStatistical Test:\n'
    stats_text += f'{p_str} {sig_str}, Cohen\'s d={cohens_d:.3f} ({effect_str})'

    fig.text(0.98, 0.02, stats_text, fontsize=7.5, ha='right', va='bottom',
             bbox=dict(boxstyle='round', facecolor='lightyellow', edgecolor='gray', alpha=0.8))

    plt.tight_layout()
    plt.savefig(output_dir / 'fig1_cpu_time_series_comparison.png', bbox_inches='tight')
    print("[OK] Figure 1 saved: CPU time series comparison")
    plt.close()

def plot_cpu_distribution(data_off, data_on, output_dir):
    """Figure 2: CPU 분포 비교 (Histogram + Box plot)"""
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(12, 8))

    cpu_off = [safe_int(row['cpu_time_ms']) for row in data_off]
    cpu_on = [safe_int(row['cpu_time_ms']) for row in data_on]

    # Histogram - Learning OFF
    ax1.hist(cpu_off, bins=50, color='#d62728', alpha=0.7, edgecolor='black')
    ax1.axvline(np.mean(cpu_off), color='black', linestyle='--', linewidth=2, label=f'Mean: {np.mean(cpu_off):.0f}ms')
    ax1.axvline(np.percentile(cpu_off, 95), color='orange', linestyle='--', linewidth=1.5, label=f'P95: {np.percentile(cpu_off, 95):.0f}ms')
    ax1.set_xlabel('CPU Time (ms/sec)')
    ax1.set_ylabel('Frequency')
    ax1.set_title('(a) Learning OFF: CPU Distribution')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Histogram - Learning ON
    ax2.hist(cpu_on, bins=50, color='#2ca02c', alpha=0.7, edgecolor='black')
    ax2.axvline(np.mean(cpu_on), color='black', linestyle='--', linewidth=2, label=f'Mean: {np.mean(cpu_on):.0f}ms')
    ax2.axvline(np.percentile(cpu_on, 95), color='orange', linestyle='--', linewidth=1.5, label=f'P95: {np.percentile(cpu_on, 95):.0f}ms')
    ax2.set_xlabel('CPU Time (ms/sec)')
    ax2.set_ylabel('Frequency')
    ax2.set_title('(b) Learning ON: CPU Distribution')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # Box plot comparison
    bp = ax3.boxplot([cpu_off, cpu_on], labels=['Learning OFF', 'Learning ON'],
                      patch_artist=True, widths=0.6)
    bp['boxes'][0].set_facecolor('#d62728')
    bp['boxes'][1].set_facecolor('#2ca02c')
    for element in ['whiskers', 'fliers', 'means', 'medians', 'caps']:
        plt.setp(bp[element], color='black')
    ax3.set_ylabel('CPU Time (ms/sec)')
    ax3.set_title('(c) Box Plot Comparison')
    ax3.grid(True, alpha=0.3, axis='y')

    # CDF (Cumulative Distribution Function)
    cpu_off_sorted = np.sort(cpu_off)
    cpu_on_sorted = np.sort(cpu_on)
    cdf_off = np.arange(1, len(cpu_off_sorted) + 1) / len(cpu_off_sorted)
    cdf_on = np.arange(1, len(cpu_on_sorted) + 1) / len(cpu_on_sorted)

    ax4.plot(cpu_off_sorted, cdf_off, color='#d62728', linewidth=2, label='Learning OFF')
    ax4.plot(cpu_on_sorted, cdf_on, color='#2ca02c', linewidth=2, label='Learning ON')
    ax4.axhline(y=0.95, color='gray', linestyle=':', alpha=0.5)
    ax4.axhline(y=0.99, color='gray', linestyle=':', alpha=0.5)
    ax4.set_xlabel('CPU Time (ms/sec)')
    ax4.set_ylabel('Cumulative Probability')
    ax4.set_title('(d) Cumulative Distribution Function (CDF)')
    ax4.legend()
    ax4.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_dir / 'fig2_cpu_distribution_analysis.png', bbox_inches='tight')
    print("[OK] Figure 2 saved: CPU distribution analysis")
    plt.close()

def plot_thread_contention(data_off, data_on, output_dir):
    """Figure 3: 스레드 경합 분석"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    # Time series
    elapsed_off = [safe_int(row['elapsed_sec']) for row in data_off]
    thread_util_off = [float(row['thread_utilization']) for row in data_off]

    elapsed_on = [safe_int(row['elapsed_sec']) for row in data_on]
    thread_util_on = [float(row['thread_utilization']) for row in data_on]

    ax1.scatter(elapsed_off, thread_util_off, c='#d62728', alpha=0.3, s=10, label='Learning OFF')
    ax1.scatter(elapsed_on, thread_util_on, c='#2ca02c', alpha=0.3, s=10, label='Learning ON')
    ax1.axhline(y=0.9, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='High Contention (90%)')
    ax1.axhline(y=1.0, color='red', linestyle='--', linewidth=1, alpha=0.6, label='Severe Contention (100%)')
    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Thread Utilization')
    ax1.set_title('(a) Thread Utilization Over Time')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Bar chart comparison
    total_off = len(data_off)
    total_on = len(data_on)

    high_off = sum(1 for row in data_off if float(row['thread_utilization']) >= 0.9) / total_off * 100
    severe_off = sum(1 for row in data_off if float(row['thread_utilization']) >= 1.0) / total_off * 100

    high_on = sum(1 for row in data_on if float(row['thread_utilization']) >= 0.9) / total_on * 100
    severe_on = sum(1 for row in data_on if float(row['thread_utilization']) >= 1.0) / total_on * 100

    x = np.arange(2)
    width = 0.35

    bars1 = ax2.bar(x - width/2, [high_off, severe_off], width, label='Learning OFF', color='#d62728', alpha=0.7)
    bars2 = ax2.bar(x + width/2, [high_on, severe_on], width, label='Learning ON', color='#2ca02c', alpha=0.7)

    ax2.set_ylabel('Percentage of Samples (%)')
    ax2.set_title('(b) Thread Contention Frequency')
    ax2.set_xticks(x)
    ax2.set_xticklabels(['High Contention\n(≥90%)', 'Severe Contention\n(100%)'])
    ax2.legend()
    ax2.grid(True, alpha=0.3, axis='y')

    # Add value labels on bars
    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.1f}%', ha='center', va='bottom', fontsize=8)

    plt.tight_layout()
    plt.savefig(output_dir / 'fig3_thread_contention_analysis.png', bbox_inches='tight')
    print("[OK] Figure 3 saved: Thread contention analysis")
    plt.close()

def plot_server_load_and_queue(data_off, data_on, output_dir):
    """Figure 4: 서버 부하 및 큐 크기"""
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(12, 10))

    elapsed_off = [safe_int(row['elapsed_sec']) for row in data_off]
    load_off = [float(row['server_load']) for row in data_off]
    queue_off = [safe_int(row['queue_size']) for row in data_off]

    elapsed_on = [safe_int(row['elapsed_sec']) for row in data_on]
    load_on = [float(row['server_load']) for row in data_on]
    queue_on = [safe_int(row['queue_size']) for row in data_on]

    # Server load time series
    ax1.plot(elapsed_off, load_off, color='#d62728', linewidth=0.8, alpha=0.7, label='Learning OFF')
    ax1.axhline(y=0.70, color='blue', linestyle='--', linewidth=1.5, label='Target Load (0.70)')
    ax1.fill_between(elapsed_off, load_off, 0.70, where=[l >= 0.70 for l in load_off],
                     alpha=0.3, color='red', interpolate=True, label='Overload')
    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Server Load')
    ax1.set_title('(a) Learning OFF: Server Load')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    ax2.plot(elapsed_on, load_on, color='#2ca02c', linewidth=0.8, alpha=0.7, label='Learning ON')
    ax2.axhline(y=0.70, color='blue', linestyle='--', linewidth=1.5, label='Target Load (0.70)')
    ax2.fill_between(elapsed_on, load_on, 0.70, where=[l >= 0.70 for l in load_on],
                     alpha=0.3, color='orange', interpolate=True, label='Overload')
    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('Server Load')
    ax2.set_title('(b) Learning ON: Server Load')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # Queue size time series
    ax3.plot(elapsed_off, queue_off, color='#d62728', linewidth=0.8, alpha=0.7, label='Learning OFF')
    ax3.axhline(y=1500, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='High Saturation (1500)')
    ax3.fill_between(elapsed_off, queue_off, alpha=0.2, color='#d62728')
    ax3.set_xlabel('Elapsed Time (seconds)')
    ax3.set_ylabel('Queue Size')
    ax3.set_title('(c) Learning OFF: Queue Size')
    ax3.legend()
    ax3.grid(True, alpha=0.3)

    ax4.plot(elapsed_on, queue_on, color='#2ca02c', linewidth=0.8, alpha=0.7, label='Learning ON')
    ax4.axhline(y=1500, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='High Saturation (1500)')
    ax4.fill_between(elapsed_on, queue_on, alpha=0.2, color='#2ca02c')
    ax4.set_xlabel('Elapsed Time (seconds)')
    ax4.set_ylabel('Queue Size')
    ax4.set_title('(d) Learning ON: Queue Size')
    ax4.legend()
    ax4.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_dir / 'fig4_server_load_and_queue.png', bbox_inches='tight')
    print("[OK] Figure 4 saved: Server load and queue analysis")
    plt.close()

def plot_weight_convergence(data_on, output_dir):
    """Figure 5: 가중치 수렴 분석"""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8))

    elapsed = [safe_int(row['elapsed_sec']) for row in data_on]

    # 가중치 시계열
    weights = {
        'OWN_STATE': [float(row['weight_own_state']) for row in data_on if row['weight_own_state']],
        'NEARBY_PLAYERS': [float(row['weight_nearby_players']) for row in data_on if row['weight_nearby_players']],
        'PROJECTILE': [float(row['weight_projectile']) for row in data_on if row['weight_projectile']],
        'CONE': [float(row['weight_cone']) for row in data_on if row['weight_cone']],
        'DAMAGE': [float(row['weight_damage']) for row in data_on if row['weight_damage']],
        'DEATH': [float(row['weight_death']) for row in data_on if row['weight_death']]
    }

    colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b']

    for (msg_type, values), color in zip(weights.items(), colors):
        if values:
            ax1.plot(elapsed[:len(values)], values, label=msg_type, linewidth=1.5, color=color)

    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Weight Value')
    ax1.set_title('(a) Weight Convergence Over Time')
    ax1.legend(loc='right')
    ax1.grid(True, alpha=0.3)

    # 최종 가중치 분포 (마지막 100 샘플)
    final_weights = {}
    for msg_type, values in weights.items():
        if values and len(values) >= 100:
            final_weights[msg_type] = np.mean(values[-100:])

    if final_weights:
        msg_types = list(final_weights.keys())
        values = list(final_weights.values())

        bars = ax2.bar(msg_types, values, color=colors[:len(msg_types)], alpha=0.7, edgecolor='black')
        ax2.set_ylabel('Final Weight Value')
        ax2.set_title('(b) Final Converged Weights (Last 100 samples average)')
        ax2.grid(True, alpha=0.3, axis='y')
        ax2.set_xticklabels(msg_types, rotation=15, ha='right')

        # Add value labels
        # Truncate to 3 decimal places to match paper (0.9490 → 0.949, not 0.950)
        for bar in bars:
            height = bar.get_height()
            # String truncation to avoid floating point rounding issues
            height_str = f'{height:.10f}'  # Get high precision
            # Find decimal point and take 3 digits after it
            if '.' in height_str:
                parts = height_str.split('.')
                display_value = parts[0] + '.' + parts[1][:3]
            else:
                display_value = f'{height:.3f}'
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                    display_value, ha='center', va='bottom', fontsize=9)

    plt.tight_layout()
    plt.savefig(output_dir / 'fig5_weight_convergence.png', bbox_inches='tight')
    print("[OK] Figure 5 saved: Weight convergence analysis")
    plt.close()

def plot_performance_summary(output_dir):
    """Figure 6: 종합 성능 비교 (Bar chart)"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    # 핵심 메트릭 개선율 (논문 Table 4 기준)
    metrics = ['CPU\nAverage', 'CPU\nP95', 'CPU\nP99', '100% Thread\nContention', 'Median\nContention']
    improvements = [48.3, 41.5, 38.2, 96.8, 93.7]  # 모두 개선율 (%)

    colors_gradient = ['#d7191c', '#fdae61', '#ffffbf', '#a6d96a', '#1a9641']

    bars = ax1.barh(metrics, improvements, color=colors_gradient, edgecolor='black', alpha=0.8)
    ax1.set_xlabel('Improvement (%)')
    ax1.set_title('(a) Key Performance Improvements')
    ax1.grid(True, alpha=0.3, axis='x')

    # Add value labels
    for i, (bar, val) in enumerate(zip(bars, improvements)):
        ax1.text(val + 2, bar.get_y() + bar.get_height()/2,
                f'{val:.1f}%', va='center', fontsize=10, fontweight='bold')

    # CPU 스파이크 제거 (실제 데이터: 1853 샘플 기준)
    categories = ['Moderate Spike\n(≥5000ms)', 'Severe Spike\n(≥6000ms)']
    off_values = [92.28, 45.28]  # Learning OFF: 1710/1853=92.28%, 839/1853=45.28%
    on_values = [0, 0]  # Learning ON: 0/1855=0%

    x = np.arange(len(categories))
    width = 0.35

    bars1 = ax2.bar(x - width/2, off_values, width, label='Learning OFF', color='#d62728', alpha=0.7)
    bars2 = ax2.bar(x + width/2, on_values, width, label='Learning ON', color='#2ca02c', alpha=0.7)

    ax2.set_ylabel('Occurrence Rate (%)')
    ax2.set_title('(b) CPU Spike Elimination')
    ax2.set_xticks(x)
    ax2.set_xticklabels(categories)
    ax2.legend()
    ax2.grid(True, alpha=0.3, axis='y')

    # Add value labels
    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            if height > 0:
                ax2.text(bar.get_x() + bar.get_width()/2., height,
                        f'{height:.1f}%', ha='center', va='bottom', fontsize=9)

    # Add "100% Elimination" annotation
    ax2.text(0.5, 70, '100% Elimination', ha='center', fontsize=12,
             fontweight='bold', color='green',
             bbox=dict(boxstyle='round,pad=0.5', facecolor='lightgreen', alpha=0.7))

    plt.tight_layout()
    plt.savefig(output_dir / 'fig6_performance_summary.png', bbox_inches='tight')
    print("[OK] Figure 6 saved: Performance summary")
    plt.close()

def plot_mechanism_diagram(output_dir):
    """Figure 7: 메커니즘 설명 다이어그램"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    # Without Learning - Vicious Cycle
    ax1.text(0.5, 0.9, 'WITHOUT LEARNING', ha='center', fontsize=14, fontweight='bold')
    ax1.text(0.5, 0.8, '(Vicious Cycle)', ha='center', fontsize=10, style='italic')

    cycle_off = [
        (0.5, 0.65, 'High Message\nTransmission'),
        (0.5, 0.50, 'Queue Saturation'),
        (0.5, 0.35, 'Thread Contention'),
        (0.5, 0.20, 'CPU Spikes'),
        (0.5, 0.05, 'System Instability')
    ]

    for i, (x, y, text) in enumerate(cycle_off):
        color = plt.cm.Reds(0.3 + i * 0.15)
        bbox = dict(boxstyle='round,pad=0.7', facecolor=color, edgecolor='black', linewidth=2)
        ax1.text(x, y, text, ha='center', va='center', fontsize=11, bbox=bbox, fontweight='bold')

        if i < len(cycle_off) - 1:
            ax1.annotate('', xy=(x, cycle_off[i+1][1] + 0.05), xytext=(x, y - 0.05),
                        arrowprops=dict(arrowstyle='->', lw=2.5, color='darkred'))

    ax1.set_xlim(0, 1)
    ax1.set_ylim(0, 1)
    ax1.axis('off')

    # With Learning - Virtuous Cycle
    ax2.text(0.5, 0.9, 'WITH LEARNING', ha='center', fontsize=14, fontweight='bold')
    ax2.text(0.5, 0.8, '(Virtuous Cycle)', ha='center', fontsize=10, style='italic')

    cycle_on = [
        (0.5, 0.65, 'Adaptive\nThrottling'),
        (0.5, 0.50, 'Controlled Queue'),
        (0.5, 0.35, 'Low Contention'),
        (0.5, 0.20, 'Stable CPU'),
        (0.5, 0.05, 'System Stability')
    ]

    for i, (x, y, text) in enumerate(cycle_on):
        color = plt.cm.Greens(0.3 + i * 0.15)
        bbox = dict(boxstyle='round,pad=0.7', facecolor=color, edgecolor='black', linewidth=2)
        ax2.text(x, y, text, ha='center', va='center', fontsize=11, bbox=bbox, fontweight='bold')

        if i < len(cycle_on) - 1:
            ax2.annotate('', xy=(x, cycle_on[i+1][1] + 0.05), xytext=(x, y - 0.05),
                        arrowprops=dict(arrowstyle='->', lw=2.5, color='darkgreen'))

    ax2.set_xlim(0, 1)
    ax2.set_ylim(0, 1)
    ax2.axis('off')

    plt.tight_layout()
    plt.savefig(output_dir / 'fig7_mechanism_comparison.png', bbox_inches='tight')
    print("[OK] Figure 7 saved: Mechanism comparison diagram")
    plt.close()

def has_new_metrics(data):
    """새로운 메트릭 컬럼 존재 여부 확인"""
    if not data:
        return False
    return 'client_input_received_per_sec' in data[0]

def plot_input_output_flow(data_off, data_on, output_dir):
    """Figure 8: 클라이언트 입력 vs 서버 출력 메시지 흐름"""
    if not has_new_metrics(data_off) or not has_new_metrics(data_on):
        print("[SKIP] Figure 8: New metrics not available in data")
        return

    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))

    # 안정화 구간 (300초 이후)
    # All data (active_players > 0 already filtered in load_csv)
    stable_off = data_off
    stable_on = data_on

    # Learning OFF - 입력
    elapsed_off = [safe_int(row['elapsed_sec']) for row in stable_off]
    client_input_off = [safe_int(row['client_input_received_per_sec']) for row in stable_off]

    ax1.plot(elapsed_off, client_input_off, color='#1f77b4', linewidth=1.2, alpha=0.7, label='Client Input')
    ax1.fill_between(elapsed_off, client_input_off, alpha=0.2, color='#1f77b4')
    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Messages per Second')
    ax1.set_title('(a) Learning OFF: Client Input Rate')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    ax1.axhline(y=np.mean(client_input_off), color='black', linestyle='--', linewidth=1,
                label=f'Avg: {np.mean(client_input_off):.0f} msg/s')

    # Learning OFF - 서버 출력
    server_output_off = [safe_int(row['messages_transmitted_per_sec']) + safe_int(row['messages_blocked_per_sec'])
                         for row in stable_off]

    ax2.plot(elapsed_off, server_output_off, color='#ff7f0e', linewidth=1.2, alpha=0.7, label='Server Output')
    ax2.fill_between(elapsed_off, server_output_off, alpha=0.2, color='#ff7f0e')
    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('Messages per Second')
    ax2.set_title('(b) Learning OFF: Server Output Generation')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    ax2.axhline(y=np.mean(server_output_off), color='black', linestyle='--', linewidth=1,
                label=f'Avg: {np.mean(server_output_off):.0f} msg/s')

    # Learning ON - 입력
    elapsed_on = [safe_int(row['elapsed_sec']) for row in stable_on]
    client_input_on = [safe_int(row['client_input_received_per_sec']) for row in stable_on]

    ax3.plot(elapsed_on, client_input_on, color='#1f77b4', linewidth=1.2, alpha=0.7, label='Client Input')
    ax3.fill_between(elapsed_on, client_input_on, alpha=0.2, color='#1f77b4')
    ax3.set_xlabel('Elapsed Time (seconds)')
    ax3.set_ylabel('Messages per Second')
    ax3.set_title('(c) Learning ON: Client Input Rate')
    ax3.legend()
    ax3.grid(True, alpha=0.3)
    ax3.axhline(y=np.mean(client_input_on), color='black', linestyle='--', linewidth=1,
                label=f'Avg: {np.mean(client_input_on):.0f} msg/s')

    # Learning ON - 서버 출력
    server_output_on = [safe_int(row['messages_transmitted_per_sec']) + safe_int(row['messages_blocked_per_sec'])
                        for row in stable_on]

    ax4.plot(elapsed_on, server_output_on, color='#ff7f0e', linewidth=1.2, alpha=0.7, label='Server Output')
    ax4.fill_between(elapsed_on, server_output_on, alpha=0.2, color='#ff7f0e')
    ax4.set_xlabel('Elapsed Time (seconds)')
    ax4.set_ylabel('Messages per Second')
    ax4.set_title('(d) Learning ON: Server Output Generation (Reduced by Feedback)')
    ax4.legend()
    ax4.grid(True, alpha=0.3)
    ax4.axhline(y=np.mean(server_output_on), color='black', linestyle='--', linewidth=1,
                label=f'Avg: {np.mean(server_output_on):.0f} msg/s')

    plt.tight_layout()
    plt.savefig(output_dir / 'fig8_input_output_flow.png', bbox_inches='tight')
    print("[OK] Figure 8 saved: Input/Output message flow analysis")
    plt.close()

def plot_input_types_breakdown(data_off, data_on, output_dir):
    """Figure 9: 클라이언트 입력 타입 분석"""
    if not has_new_metrics(data_off) or not has_new_metrics(data_on):
        print("[SKIP] Figure 9: New metrics not available in data")
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    # 안정화 구간
    # All data (active_players > 0 already filtered in load_csv)
    stable_off = data_off
    stable_on = data_on

    # Learning OFF - 입력 타입별 평균
    move_off = np.mean([safe_int(row['client_input_move']) for row in stable_off])
    shoot_off = np.mean([safe_int(row['client_input_shoot']) for row in stable_off])
    cone_off = np.mean([safe_int(row['client_input_cone']) for row in stable_off])

    # Learning ON - 입력 타입별 평균
    move_on = np.mean([safe_int(row['client_input_move']) for row in stable_on])
    shoot_on = np.mean([safe_int(row['client_input_shoot']) for row in stable_on])
    cone_on = np.mean([safe_int(row['client_input_cone']) for row in stable_on])

    # Stacked bar chart
    categories = ['Learning OFF', 'Learning ON']
    move_values = [move_off, move_on]
    shoot_values = [shoot_off, shoot_on]
    cone_values = [cone_off, cone_on]

    x = np.arange(len(categories))
    width = 0.5

    bars1 = ax1.bar(x, move_values, width, label='MOVE', color='#1f77b4', alpha=0.8)
    bars2 = ax1.bar(x, shoot_values, width, bottom=move_values, label='SHOOT', color='#ff7f0e', alpha=0.8)
    bars3 = ax1.bar(x, cone_values, width,
                    bottom=[m+s for m, s in zip(move_values, shoot_values)],
                    label='CONE', color='#2ca02c', alpha=0.8)

    ax1.set_ylabel('Input Messages per Second')
    ax1.set_title('(a) Client Input Breakdown by Type')
    ax1.set_xticks(x)
    ax1.set_xticklabels(categories)
    ax1.legend()
    ax1.grid(True, alpha=0.3, axis='y')

    # Add total labels
    total_off = move_off + shoot_off + cone_off
    total_on = move_on + shoot_on + cone_on
    ax1.text(0, total_off + 50, f'Total: {total_off:.0f}', ha='center', fontweight='bold')
    ax1.text(1, total_on + 50, f'Total: {total_on:.0f}', ha='center', fontweight='bold')

    # Pie chart comparison
    colors = ['#1f77b4', '#ff7f0e', '#2ca02c']

    # Learning OFF pie
    sizes_off = [move_off, shoot_off, cone_off]
    labels_off = [f'MOVE\n{move_off:.0f}\n({move_off/total_off*100:.1f}%)',
                  f'SHOOT\n{shoot_off:.0f}\n({shoot_off/total_off*100:.1f}%)',
                  f'CONE\n{cone_off:.0f}\n({cone_off/total_off*100:.1f}%)']

    ax2.pie(sizes_off, labels=labels_off, colors=colors, autopct='', startangle=90,
            wedgeprops={'edgecolor': 'black', 'linewidth': 1.5})
    ax2.set_title('(b) Input Type Distribution (Both conditions similar)')

    plt.tight_layout()
    plt.savefig(output_dir / 'fig9_input_types_breakdown.png', bbox_inches='tight')
    print("[OK] Figure 9 saved: Client input types breakdown")
    plt.close()

def plot_nearby_players_analysis(data_off, data_on, output_dir):
    """Figure 10: 주변 플레이어 분석 (시야 범위)"""
    if not has_new_metrics(data_off) or not has_new_metrics(data_on):
        print("[SKIP] Figure 10: New metrics not available in data")
        return

    # 3행 2열로 변경 (시계열을 분리)
    fig = plt.figure(figsize=(14, 12))
    gs = fig.add_gridspec(3, 2, hspace=0.3, wspace=0.3)

    ax1 = fig.add_subplot(gs[0, :])  # 첫 행 전체 (Learning OFF)
    ax2 = fig.add_subplot(gs[1, :])  # 둘째 행 전체 (Learning ON)
    ax3 = fig.add_subplot(gs[2, 0])  # 셋째 행 왼쪽
    ax4 = fig.add_subplot(gs[2, 1])  # 셋째 행 오른쪽

    # 안정화 구간
    # All data (active_players > 0 already filtered in load_csv)
    stable_off = data_off
    stable_on = data_on

    # Time series - Learning OFF (분리됨)
    elapsed_off = [safe_int(row['elapsed_sec']) for row in stable_off]
    avg_nearby_off = [float(row['avg_nearby_players_count']) for row in stable_off]

    # Moving average (window=20)
    window = 20
    if len(avg_nearby_off) >= window:
        avg_nearby_off_smooth = np.convolve(avg_nearby_off, np.ones(window)/window, mode='valid')
        elapsed_off_smooth = elapsed_off[window-1:]
    else:
        avg_nearby_off_smooth = avg_nearby_off
        elapsed_off_smooth = elapsed_off

    # 원본 데이터 (반투명)
    ax1.plot(elapsed_off, avg_nearby_off, color='#d62728', linewidth=0.5, alpha=0.3, label='Raw data')
    # Moving average (진하게)
    ax1.plot(elapsed_off_smooth, avg_nearby_off_smooth, color='#d62728', linewidth=2, alpha=0.9, label='Moving avg (20 samples)')
    # 평균선
    mean_off = np.mean(avg_nearby_off)
    ax1.axhline(y=mean_off, color='black', linestyle='--', linewidth=1.5, label=f'Mean: {mean_off:.1f}')
    # 표준편차 범위
    std_off_val = np.std(avg_nearby_off)
    ax1.axhspan(mean_off - std_off_val, mean_off + std_off_val, alpha=0.1, color='gray', label=f'±1 StdDev: ±{std_off_val:.1f}')

    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Average Nearby Players')
    ax1.set_title('(a) Learning OFF: Average Nearby Players Count Over Time', fontweight='bold')
    ax1.legend(loc='upper right')
    ax1.grid(True, alpha=0.3)

    # Time series - Learning ON (분리됨) - 시야 범위 vs 실제 전송된 플레이어 수
    elapsed_on = [safe_int(row['elapsed_sec']) for row in stable_on]
    avg_nearby_on = [float(row['avg_nearby_players_count']) for row in stable_on]

    # 실제 전송된 플레이어 수 (적응형 필터링 후)
    avg_transmitted_on = [float(row['avg_transmitted_players_count']) for row in stable_on]

    # Moving average - 시야 범위 내 플레이어 수
    if len(avg_nearby_on) >= window:
        avg_nearby_on_smooth = np.convolve(avg_nearby_on, np.ones(window)/window, mode='valid')
        elapsed_on_smooth = elapsed_on[window-1:]
    else:
        avg_nearby_on_smooth = avg_nearby_on
        elapsed_on_smooth = elapsed_on

    # Moving average - 실제 전송된 플레이어 수
    if len(avg_transmitted_on) >= window:
        avg_transmitted_on_smooth = np.convolve(avg_transmitted_on, np.ones(window)/window, mode='valid')
    else:
        avg_transmitted_on_smooth = avg_transmitted_on

    # 시야 범위 내 플레이어 수 (파란색)
    ax2.plot(elapsed_on, avg_nearby_on, color='#1f77b4', linewidth=0.5, alpha=0.2,
             label='Visible players (raw)')
    ax2.plot(elapsed_on_smooth, avg_nearby_on_smooth, color='#1f77b4', linewidth=2.5, alpha=0.9,
             label='Visible players (avg)', linestyle='-')

    # 실제 전송된 플레이어 수 (초록색)
    ax2.plot(elapsed_on, avg_transmitted_on, color='#2ca02c', linewidth=0.5, alpha=0.2,
             label='Transmitted players (raw)')
    ax2.plot(elapsed_on_smooth, avg_transmitted_on_smooth, color='#2ca02c', linewidth=2.5, alpha=0.9,
             label='Transmitted players (avg)', linestyle='-')

    # 평균선들
    mean_nearby_on = np.mean(avg_nearby_on)
    mean_transmitted_on = np.mean(avg_transmitted_on)
    mean_on = np.mean(avg_nearby_on)
    std_on_val = np.std(avg_nearby_on)

    ax2.axhline(y=mean_nearby_on, color='#1f77b4', linestyle=':', linewidth=2, alpha=0.7,
                label=f'Visible mean: {mean_nearby_on:.1f}')
    ax2.axhline(y=mean_transmitted_on, color='#2ca02c', linestyle=':', linewidth=2, alpha=0.7,
                label=f'Transmitted mean: {mean_transmitted_on:.1f}')

    # 표준편차 범위 (시야 범위)
    std_nearby_on = np.std(avg_nearby_on)
    ax2.axhspan(mean_nearby_on - std_nearby_on, mean_nearby_on + std_nearby_on,
                alpha=0.05, color='#1f77b4')

    # 감소율 표시 (텍스트 박스)
    reduction_pct = (1 - mean_transmitted_on / mean_nearby_on) * 100 if mean_nearby_on > 0 else 0
    ax2.text(0.02, 0.98,
             f'Adaptive Filtering Effect:\n{reduction_pct:.1f}% player reduction\n({mean_nearby_on:.1f} → {mean_transmitted_on:.1f} players)\nFiltered by load',
             transform=ax2.transAxes, fontsize=10, verticalalignment='top',
             bbox=dict(boxstyle='round,pad=0.5', facecolor='yellow', alpha=0.3, edgecolor='red', linewidth=2))

    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('Average Players Count')
    ax2.set_title('(b) Learning ON: Visible vs Transmitted Players (Adaptive Filtering)', fontweight='bold')
    ax2.legend(loc='upper right', fontsize=8, ncol=2)
    ax2.grid(True, alpha=0.3)

    # (c) 시야 범위 vs 실제 전송 대상 비교
    avg_off_mean = np.mean(avg_nearby_off)
    avg_on_mean = np.mean(avg_nearby_on)

    # 실제 전송된 NEARBY_PLAYERS 메시지 수 계산
    # transmitted_nearby_players / active_players = 플레이어당 전송된 nearby 메시지 수
    # 하지만 우리가 원하는 것은: 실제로 몇 명의 주변 플레이어에게 메시지를 보냈는가
    # NEARBY_PLAYERS 메시지는 한 번에 여러 플레이어 정보를 포함
    # transmitted_nearby_players는 전체 메시지 개수이므로,
    # 실제 전송 대상 = (transmitted_nearby_players / active_players)
    # 더 정확하게는: state_update_success_per_sec가 실제 전송 횟수

    # 시야 범위 내 플레이어 vs 실제 메시지 전송 횟수 비교
    # state_update_success = OWN_STATE 전송 성공 횟수 (플레이어당)
    # transmitted_nearby_players = NEARBY_PLAYERS 메시지 전송 수

    # 평균 계산
    avg_state_success_off = np.mean([safe_int(row['state_update_success_per_sec']) for row in stable_off])
    avg_state_success_on = np.mean([safe_int(row['state_update_success_per_sec']) for row in stable_on])

    x = np.arange(2)
    width = 0.35

    # 시야 범위 내 플레이어 (파란색)
    bars1 = ax3.bar(x - width/2, [avg_off_mean, avg_on_mean], width,
                    label='Visible Players (in range)', color='#1f77b4', alpha=0.7, edgecolor='black')
    # 실제 전송 성공 횟수 (초록색)
    bars2 = ax3.bar(x + width/2, [avg_state_success_off, avg_state_success_on], width,
                    label='Actual Transmissions', color='#2ca02c', alpha=0.7, edgecolor='black')

    ax3.set_ylabel('Count / Messages per Second')
    ax3.set_title('(c) Visible vs Transmitted: Adaptive Filtering Effect', fontweight='bold')
    ax3.set_xticks(x)
    ax3.set_xticklabels(['Learning OFF', 'Learning ON'])
    ax3.legend(loc='upper right')
    ax3.grid(True, alpha=0.3, axis='y')

    # Add value labels
    for bar1, bar2, label_x in zip(bars1, bars2, x):
        # Visible players
        height1 = bar1.get_height()
        ax3.text(bar1.get_x() + bar1.get_width()/2., height1,
                f'{height1:.1f}', ha='center', va='bottom', fontsize=9, fontweight='bold')

        # Actual transmissions
        height2 = bar2.get_height()
        ax3.text(bar2.get_x() + bar2.get_width()/2., height2,
                f'{height2:.0f}', ha='center', va='bottom', fontsize=9, fontweight='bold')

        # Reduction percentage (Learning ON만)
        if label_x == 1:  # Learning ON
            reduction = (1 - avg_state_success_on / avg_on_mean) * 100 if avg_on_mean > 0 else 0
            ax3.text(label_x, max(height1, height2) * 1.15,
                    f'↓{reduction:.1f}%\nfiltered',
                    ha='center', fontsize=9, color='red', fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.3', facecolor='yellow', alpha=0.3))

    # Distribution comparison (ax4) - Box plot으로 변경
    data_to_plot = [avg_nearby_off, avg_nearby_on]
    bp = ax4.boxplot(data_to_plot, labels=['Learning OFF', 'Learning ON'],
                     patch_artist=True, widths=0.6,
                     showmeans=True, meanline=False,
                     boxprops=dict(alpha=0.7, linewidth=1.5),
                     medianprops=dict(color='black', linewidth=2),
                     meanprops=dict(marker='D', markerfacecolor='red', markeredgecolor='red', markersize=8),
                     whiskerprops=dict(linewidth=1.5),
                     capprops=dict(linewidth=1.5))

    # 색상 지정
    bp['boxes'][0].set_facecolor('#d62728')
    bp['boxes'][1].set_facecolor('#2ca02c')

    ax4.set_ylabel('Average Nearby Players')
    ax4.set_title('(d) Distribution Comparison (Box Plot)', fontweight='bold')
    ax4.grid(True, alpha=0.3, axis='y')

    # 통계 정보 추가
    stats_text = f'OFF: μ={mean_off:.1f}, σ={std_off_val:.1f}\nON:  μ={mean_on:.1f}, σ={std_on_val:.1f}'
    ax4.text(0.98, 0.98, stats_text, transform=ax4.transAxes,
             fontsize=9, verticalalignment='top', horizontalalignment='right',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

    plt.savefig(output_dir / 'fig10_nearby_players_analysis.png', bbox_inches='tight')
    print("[OK] Figure 10 saved: Nearby players analysis")
    plt.close()

def plot_state_update_throttling(data_off, data_on, output_dir):
    """Figure 11: 상태 업데이트 스로틀링 분석"""
    if not has_new_metrics(data_off) or not has_new_metrics(data_on):
        print("[SKIP] Figure 11: New metrics not available in data")
        return

    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))

    # 안정화 구간
    # All data (active_players > 0 already filtered in load_csv)
    stable_off = data_off
    stable_on = data_on

    # Time series - Learning OFF
    elapsed_off = [safe_int(row['elapsed_sec']) for row in stable_off]
    attempts_off = [safe_int(row['state_update_attempts_per_sec']) for row in stable_off]
    success_off = [safe_int(row['state_update_success_per_sec']) for row in stable_off]
    throttled_off = [safe_int(row['state_update_throttled_per_sec']) for row in stable_off]

    ax1.plot(elapsed_off, attempts_off, color='#1f77b4', linewidth=1.5, label='Attempts', alpha=0.8)
    ax1.plot(elapsed_off, success_off, color='#2ca02c', linewidth=1.5, label='Success', alpha=0.8)
    ax1.plot(elapsed_off, throttled_off, color='#d62728', linewidth=1.5, label='Throttled', alpha=0.8)
    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Updates per Second')
    ax1.set_title('(a) Learning OFF: State Update Pattern')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Time series - Learning ON
    elapsed_on = [safe_int(row['elapsed_sec']) for row in stable_on]
    attempts_on = [safe_int(row['state_update_attempts_per_sec']) for row in stable_on]
    success_on = [safe_int(row['state_update_success_per_sec']) for row in stable_on]
    throttled_on = [safe_int(row['state_update_throttled_per_sec']) for row in stable_on]

    ax2.plot(elapsed_on, attempts_on, color='#1f77b4', linewidth=1.5, label='Attempts', alpha=0.8)
    ax2.plot(elapsed_on, success_on, color='#2ca02c', linewidth=1.5, label='Success', alpha=0.8)
    ax2.plot(elapsed_on, throttled_on, color='#d62728', linewidth=1.5, label='Throttled', alpha=0.8)
    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('Updates per Second')
    ax2.set_title('(b) Learning ON: State Update Pattern')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # Stacked area chart - Learning OFF
    ax3.fill_between(elapsed_off, 0, success_off, label='Success', color='#2ca02c', alpha=0.6)
    ax3.fill_between(elapsed_off, success_off, attempts_off, label='Throttled', color='#d62728', alpha=0.6)
    ax3.set_xlabel('Elapsed Time (seconds)')
    ax3.set_ylabel('Updates per Second')
    ax3.set_title('(c) Learning OFF: Success vs Throttled (Stacked)')
    ax3.legend()
    ax3.grid(True, alpha=0.3)

    # Stacked area chart - Learning ON
    ax4.fill_between(elapsed_on, 0, success_on, label='Success', color='#2ca02c', alpha=0.6)
    ax4.fill_between(elapsed_on, success_on, attempts_on, label='Throttled', color='#d62728', alpha=0.6)
    ax4.set_xlabel('Elapsed Time (seconds)')
    ax4.set_ylabel('Updates per Second')
    ax4.set_title('(d) Learning ON: Success vs Throttled (Stacked)')
    ax4.legend()
    ax4.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(output_dir / 'fig11_state_update_throttling.png', bbox_inches='tight')
    print("[OK] Figure 11 saved: State update throttling analysis")
    plt.close()

def plot_throttling_rate_comparison(data_off, data_on, output_dir):
    """Figure 12: 스로틀링 비율 비교"""
    if not has_new_metrics(data_off) or not has_new_metrics(data_on):
        print("[SKIP] Figure 12: New metrics not available in data")
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    # 안정화 구간
    # All data (active_players > 0 already filtered in load_csv)
    stable_off = data_off
    stable_on = data_on

    # Calculate average values
    avg_attempts_off = np.mean([safe_int(row['state_update_attempts_per_sec']) for row in stable_off])
    avg_success_off = np.mean([safe_int(row['state_update_success_per_sec']) for row in stable_off])
    avg_throttled_off = np.mean([safe_int(row['state_update_throttled_per_sec']) for row in stable_off])

    avg_attempts_on = np.mean([safe_int(row['state_update_attempts_per_sec']) for row in stable_on])
    avg_success_on = np.mean([safe_int(row['state_update_success_per_sec']) for row in stable_on])
    avg_throttled_on = np.mean([safe_int(row['state_update_throttled_per_sec']) for row in stable_on])

    # Bar chart comparison
    categories = ['Attempts', 'Success', 'Throttled']
    off_values = [avg_attempts_off, avg_success_off, avg_throttled_off]
    on_values = [avg_attempts_on, avg_success_on, avg_throttled_on]

    x = np.arange(len(categories))
    width = 0.35

    bars1 = ax1.bar(x - width/2, off_values, width, label='Learning OFF', color='#d62728', alpha=0.7)
    bars2 = ax1.bar(x + width/2, on_values, width, label='Learning ON', color='#2ca02c', alpha=0.7)

    ax1.set_ylabel('Updates per Second')
    ax1.set_title('(a) State Update Comparison')
    ax1.set_xticks(x)
    ax1.set_xticklabels(categories)
    ax1.legend()
    ax1.grid(True, alpha=0.3, axis='y')

    # Add value labels
    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.0f}', ha='center', va='bottom', fontsize=9)

    # Throttling rate pie charts
    throttle_rate_off = (avg_throttled_off / avg_attempts_off * 100) if avg_attempts_off > 0 else 0
    success_rate_off = (avg_success_off / avg_attempts_off * 100) if avg_attempts_off > 0 else 0

    throttle_rate_on = (avg_throttled_on / avg_attempts_on * 100) if avg_attempts_on > 0 else 0
    success_rate_on = (avg_success_on / avg_attempts_on * 100) if avg_attempts_on > 0 else 0

    # Create comparison bars for rates
    rate_categories = ['Success Rate', 'Throttle Rate']
    off_rates = [success_rate_off, throttle_rate_off]
    on_rates = [success_rate_on, throttle_rate_on]

    x2 = np.arange(len(rate_categories))

    bars3 = ax2.bar(x2 - width/2, off_rates, width, label='Learning OFF', color='#d62728', alpha=0.7)
    bars4 = ax2.bar(x2 + width/2, on_rates, width, label='Learning ON', color='#2ca02c', alpha=0.7)

    ax2.set_ylabel('Percentage (%)')
    ax2.set_title('(b) Throttling Rate Comparison')
    ax2.set_xticks(x2)
    ax2.set_xticklabels(rate_categories)
    ax2.legend()
    ax2.grid(True, alpha=0.3, axis='y')
    ax2.set_ylim(0, 100)

    # Add value labels
    for bars in [bars3, bars4]:
        for bar in bars:
            height = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.1f}%', ha='center', va='bottom', fontsize=9)

    plt.tight_layout()
    plt.savefig(output_dir / 'fig12_throttling_rate_comparison.png', bbox_inches='tight')
    print("[OK] Figure 12 saved: Throttling rate comparison")
    plt.close()

def plot_game_activity_analysis(data_off, data_on, output_dir):
    """Figure 13: 게임 활동 분석 (품질 유지 검증)"""
    if not has_new_metrics(data_off) or not has_new_metrics(data_on):
        print("[SKIP] Figure 13: New metrics not available in data")
        return

    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(12, 10))

    # 안정화 구간
    # All data (active_players > 0 already filtered in load_csv)
    stable_off = data_off
    stable_on = data_on

    # Time series - Projectile shots
    elapsed_off = [safe_int(row['elapsed_sec']) for row in stable_off]
    projectile_off = [safe_int(row['projectile_shots_per_sec']) for row in stable_off]

    elapsed_on = [safe_int(row['elapsed_sec']) for row in stable_on]
    projectile_on = [safe_int(row['projectile_shots_per_sec']) for row in stable_on]

    ax1.plot(elapsed_off, projectile_off, color='#d62728', linewidth=1, alpha=0.7, label='Learning OFF')
    ax1.plot(elapsed_on, projectile_on, color='#2ca02c', linewidth=1, alpha=0.7, label='Learning ON')
    ax1.axhline(y=np.mean(projectile_off), color='#d62728', linestyle='--', linewidth=1)
    ax1.axhline(y=np.mean(projectile_on), color='#2ca02c', linestyle='--', linewidth=1)
    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Shots per Second')
    ax1.set_title('(a) Projectile Activity Over Time')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Time series - Cone attacks
    cone_off = [safe_int(row['cone_attacks_per_sec']) for row in stable_off]
    cone_on = [safe_int(row['cone_attacks_per_sec']) for row in stable_on]

    ax2.plot(elapsed_off, cone_off, color='#d62728', linewidth=1, alpha=0.7, label='Learning OFF')
    ax2.plot(elapsed_on, cone_on, color='#2ca02c', linewidth=1, alpha=0.7, label='Learning ON')
    ax2.axhline(y=np.mean(cone_off), color='#d62728', linestyle='--', linewidth=1)
    ax2.axhline(y=np.mean(cone_on), color='#2ca02c', linestyle='--', linewidth=1)
    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('Attacks per Second')
    ax2.set_title('(b) Cone Attack Activity Over Time')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # Time series - Damage events
    damage_off = [safe_int(row['damage_events_per_sec']) for row in stable_off]
    damage_on = [safe_int(row['damage_events_per_sec']) for row in stable_on]

    ax3.plot(elapsed_off, damage_off, color='#d62728', linewidth=1, alpha=0.7, label='Learning OFF')
    ax3.plot(elapsed_on, damage_on, color='#2ca02c', linewidth=1, alpha=0.7, label='Learning ON')
    ax3.axhline(y=np.mean(damage_off), color='#d62728', linestyle='--', linewidth=1)
    ax3.axhline(y=np.mean(damage_on), color='#2ca02c', linestyle='--', linewidth=1)
    ax3.set_xlabel('Elapsed Time (seconds)')
    ax3.set_ylabel('Damage Events per Second')
    ax3.set_title('(c) Damage Events Over Time')
    ax3.legend()
    ax3.grid(True, alpha=0.3)

    # Average comparison bar chart
    avg_projectile_off = np.mean(projectile_off)
    avg_projectile_on = np.mean(projectile_on)
    avg_cone_off = np.mean(cone_off)
    avg_cone_on = np.mean(cone_on)
    avg_damage_off = np.mean(damage_off)
    avg_damage_on = np.mean(damage_on)
    avg_death_off = np.mean([safe_int(row['death_events_per_sec']) for row in stable_off])
    avg_death_on = np.mean([safe_int(row['death_events_per_sec']) for row in stable_on])

    categories = ['Projectile', 'Cone', 'Damage', 'Death']
    off_values = [avg_projectile_off, avg_cone_off, avg_damage_off, avg_death_off]
    on_values = [avg_projectile_on, avg_cone_on, avg_damage_on, avg_death_on]

    x = np.arange(len(categories))
    width = 0.35

    bars1 = ax4.bar(x - width/2, off_values, width, label='Learning OFF', color='#d62728', alpha=0.7)
    bars2 = ax4.bar(x + width/2, on_values, width, label='Learning ON', color='#2ca02c', alpha=0.7)

    ax4.set_ylabel('Events per Second')
    ax4.set_title('(d) Game Activity Comparison (Quality Maintained)')
    ax4.set_xticks(x)
    ax4.set_xticklabels(categories)
    ax4.legend()
    ax4.grid(True, alpha=0.3, axis='y')

    # Add value labels and difference
    for i, (bar1, bar2, off_val, on_val) in enumerate(zip(bars1, bars2, off_values, on_values)):
        # OFF value
        ax4.text(bar1.get_x() + bar1.get_width()/2., bar1.get_height(),
                f'{off_val:.1f}', ha='center', va='bottom', fontsize=8)
        # ON value
        ax4.text(bar2.get_x() + bar2.get_width()/2., bar2.get_height(),
                f'{on_val:.1f}', ha='center', va='bottom', fontsize=8)

        # Difference percentage
        diff_pct = ((on_val - off_val) / off_val * 100) if off_val > 0 else 0
        color = 'green' if abs(diff_pct) < 5 else 'orange'
        ax4.text(i, max(off_val, on_val) * 1.15, f'{diff_pct:+.1f}%',
                ha='center', fontsize=8, color=color, fontweight='bold')

    plt.tight_layout()
    plt.savefig(output_dir / 'fig13_game_activity_analysis.png', bbox_inches='tight')
    print("[OK] Figure 13 saved: Game activity analysis")
    plt.close()

def merge_datasets_with_stats(datasets):
    """
    여러 실험 데이터를 통합하여 평균 데이터셋 생성
    각 elapsed_sec마다 모든 실험의 평균값으로 합성
    전체 플레이어 연결 구간 포함 (active_players > 0)
    """
    aligned = align_time_series(datasets)
    merged = []

    for elapsed_sec in sorted(aligned.keys()):
        rows = aligned[elapsed_sec]
        if not rows:
            continue

        # Get all column names from first row
        columns = rows[0].keys()
        merged_row = {'elapsed_sec': str(elapsed_sec)}

        for col in columns:
            if col == 'elapsed_sec':
                continue

            try:
                values = [float(row[col]) for row in rows if col in row and row[col] != '']
                if values:
                    mean_val = np.mean(values)
                    # 정수형 메트릭은 반올림하여 정수로 저장
                    if col in ['cpu_time_ms', 'queue_size', 'active_threads', 'active_players',
                               'active_objects', 'gc_count'] or '_count' in col:
                        merged_row[col] = str(int(round(mean_val)))
                    # 가중치는 4자리 정밀도 유지
                    elif 'weight_' in col:
                        merged_row[col] = f"{mean_val:.4f}"
                    # 나머지는 2자리 소수
                    else:
                        merged_row[col] = f"{mean_val:.2f}"
                else:
                    merged_row[col] = '0'
            except (ValueError, TypeError):
                # 문자열이나 변환 불가능한 값은 첫 번째 값 사용
                merged_row[col] = rows[0].get(col, '0')

        merged.append(merged_row)

    return merged

def main():
    print("\n" + "="*80)
    print("  논문용 고품질 그래프 생성 (다중 실험 통계 분석)")
    print("="*80 + "\n")

    # 다중 실험 파일 로드 (glob 패턴 사용)
    print("Loading multiple experiments...")
    print("\n[Learning OFF]")
    datasets_off = load_multiple_experiments(r"c:\Workspace\DF\lears-game\logs\metrics_learning_OFF_*.csv")
    print(f"[OK] Loaded {len(datasets_off)} experiments\n")

    print("[Learning ON]")
    datasets_on = load_multiple_experiments(r"c:\Workspace\DF\lears-game\logs\metrics_learning_ON_*.csv")
    print(f"[OK] Loaded {len(datasets_on)} experiments\n")

    # 다중 실험 데이터를 평균으로 합성 (기존 plot 함수들과 호환)
    print("Merging datasets with statistical averaging...")
    data_off = merge_datasets_with_stats(datasets_off)
    data_on = merge_datasets_with_stats(datasets_on)
    print(f"[OK] Learning OFF: {len(data_off)} samples (averaged from {len(datasets_off)} experiments)")
    print(f"[OK] Learning ON:  {len(data_on)} samples (averaged from {len(datasets_on)} experiments)")

    # 새 메트릭 존재 여부 확인
    has_new = has_new_metrics(data_off) and has_new_metrics(data_on)
    if has_new:
        print("[OK] New metrics detected in dataset")
    else:
        print("[WARN] New metrics not found - only basic graphs will be generated")
    print()

    # 출력 디렉토리 생성
    output_dir = create_output_dir()
    print(f"Output directory: {output_dir.absolute()}\n")

    # 그래프 생성
    print("Generating figures...\n")
    print("=" * 80)
    print("BASIC GRAPHS (Original paper figures)")
    print("=" * 80 + "\n")

    # Figure 1은 다중 실험 데이터로 신뢰구간 표시
    plot_cpu_comparison(datasets_off, datasets_on, output_dir)
    plot_cpu_distribution(data_off, data_on, output_dir)
    plot_thread_contention(data_off, data_on, output_dir)
    plot_server_load_and_queue(data_off, data_on, output_dir)
    plot_weight_convergence(data_on, output_dir)
    plot_performance_summary(output_dir)
    plot_mechanism_diagram(output_dir)

    basic_count = 7

    # 새 메트릭 기반 그래프 생성
    new_count = 0
    if has_new:
        print("\n" + "=" * 80)
        print("EXTENDED GRAPHS (New metrics analysis)")
        print("=" * 80 + "\n")

        plot_input_output_flow(data_off, data_on, output_dir)
        plot_input_types_breakdown(data_off, data_on, output_dir)
        plot_nearby_players_analysis(data_off, data_on, output_dir)
        plot_state_update_throttling(data_off, data_on, output_dir)
        plot_throttling_rate_comparison(data_off, data_on, output_dir)
        plot_game_activity_analysis(data_off, data_on, output_dir)

        new_count = 6

    # PPT용 특별 그래프
    print("\n" + "=" * 80)
    print("PPT PRESENTATION GRAPHS")
    print("=" * 80 + "\n")

    plot_causal_chain_timeseries(data_off, data_on, output_dir)

    ppt_count = 1

    print("\n" + "="*80)
    print(f"  Complete! {basic_count + new_count + ppt_count} graphs generated successfully.")
    print("="*80)
    print(f"\nOutput location: {output_dir.absolute()}")
    print("\n[BASIC GRAPHS - Original Paper Figures]")
    print("  - fig1_cpu_time_series_comparison.png")
    print("  - fig2_cpu_distribution_analysis.png")
    print("  - fig3_thread_contention_analysis.png")
    print("  - fig4_server_load_and_queue.png")
    print("  - fig5_weight_convergence.png")
    print("  - fig6_performance_summary.png")
    print("  - fig7_mechanism_comparison.png")

    if has_new:
        print("\n[EXTENDED GRAPHS - New Metrics Analysis]")
        print("  - fig8_input_output_flow.png")
        print("  - fig9_input_types_breakdown.png")
        print("  - fig10_nearby_players_analysis.png")
        print("  - fig11_state_update_throttling.png")
        print("  - fig12_throttling_rate_comparison.png")
        print("  - fig13_game_activity_analysis.png")
    else:
        print("\n[NOTE]")
        print("  Extended graphs (Fig 8-13) require new metrics data.")
        print("  Run experiments with updated code to generate these graphs.")

if __name__ == "__main__":
    main()
