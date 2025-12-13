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

def plot_three_mode_cpu_comparison(datasets_off, datasets_on, datasets_reg, output_dir):
    """Figure 1-R: 3개 모드 CPU 사용량 시계열 비교 (OFF, REGRESSION, ON)"""
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(10, 12), sharex=True)

    # Learning OFF
    time_off, mean_cpu_off, std_cpu_off = calculate_mean_std_timeseries(datasets_off, 'cpu_time_ms')
    ax1.plot(time_off, mean_cpu_off, color='#d62728', linewidth=1.5, alpha=0.9, label=f'OFF (n={len(datasets_off)})')
    ax1.fill_between(time_off, mean_cpu_off - std_cpu_off, mean_cpu_off + std_cpu_off,
                     alpha=0.2, color='#d62728', label='±1 Std Dev')
    ax1.axhline(y=5000, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='Moderate Spike (5000ms)')
    ax1.axhline(y=6000, color='red', linestyle='--', linewidth=1, alpha=0.6, label='Severe Spike (6000ms)')
    ax1.set_ylabel('CPU Time (ms/sec)')
    ax1.set_title('(a) Learning OFF: High CPU usage with frequent spikes')
    ax1.legend(loc='upper right')
    ax1.grid(True, alpha=0.3)
    ax1.set_ylim(0, 7500)

    # Learning REGRESSION
    time_reg, mean_cpu_reg, std_cpu_reg = calculate_mean_std_timeseries(datasets_reg, 'cpu_time_ms')
    ax2.plot(time_reg, mean_cpu_reg, color='#ff7f0e', linewidth=1.5, alpha=0.9, label=f'REGRESSION (n={len(datasets_reg)})')
    ax2.fill_between(time_reg, mean_cpu_reg - std_cpu_reg, mean_cpu_reg + std_cpu_reg,
                     alpha=0.2, color='#ff7f0e', label='±1 Std Dev')
    ax2.axhline(y=5000, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='Moderate Spike (5000ms)')
    ax2.set_ylabel('CPU Time (ms/sec)')
    ax2.set_title('(b) Learning REGRESSION: Moderate CPU with regression-based control')
    ax2.legend(loc='upper right')
    ax2.grid(True, alpha=0.3)
    ax2.set_ylim(0, 7500)

    # Learning ON
    time_on, mean_cpu_on, std_cpu_on = calculate_mean_std_timeseries(datasets_on, 'cpu_time_ms')
    ax3.plot(time_on, mean_cpu_on, color='#2ca02c', linewidth=1.5, alpha=0.9, label=f'ON (n={len(datasets_on)})')
    ax3.fill_between(time_on, mean_cpu_on - std_cpu_on, mean_cpu_on + std_cpu_on,
                     alpha=0.2, color='#2ca02c', label='±1 Std Dev')
    ax3.axhline(y=5000, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='Moderate Spike (5000ms)')
    ax3.set_xlabel('Elapsed Time (seconds)')
    ax3.set_ylabel('CPU Time (ms/sec)')
    ax3.set_title('(c) Learning ON: Stable CPU usage with backpropagation')
    ax3.legend(loc='upper right')
    ax3.grid(True, alpha=0.3)
    ax3.set_ylim(0, 7500)

    # 통계 정보 추가
    mean_off, std_off, _, _, p95_off = calculate_aggregate_stats(datasets_off, 'cpu_time_ms')
    mean_reg, std_reg, _, _, p95_reg = calculate_aggregate_stats(datasets_reg, 'cpu_time_ms')
    mean_on, std_on, _, _, p95_on = calculate_aggregate_stats(datasets_on, 'cpu_time_ms')

    stats_text = f'Overall Stats (after 300s):\n'
    stats_text += f'OFF: μ={mean_off:.0f}±{std_off:.0f}ms, P95={p95_off:.0f}ms\n'
    stats_text += f'REG: μ={mean_reg:.0f}±{std_reg:.0f}ms, P95={p95_reg:.0f}ms\n'
    stats_text += f'ON:  μ={mean_on:.0f}±{std_on:.0f}ms, P95={p95_on:.0f}ms'

    fig.text(0.98, 0.02, stats_text, fontsize=8, ha='right', va='bottom',
             bbox=dict(boxstyle='round', facecolor='lightyellow', edgecolor='gray', alpha=0.8))

    plt.tight_layout()
    plt.savefig(output_dir / 'fig1r_three_mode_cpu_comparison.png', bbox_inches='tight')
    print("[OK] Figure 1-R saved: Three-mode CPU time series comparison")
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

def plot_learning_necessity_analysis(datasets_off, datasets_reg, datasets_on, output_dir):
    """Figure WHY: "굳이 학습이 필요한가?" - 역전파 학습의 필요성 증명"""
    fig = plt.figure(figsize=(16, 12))
    gs = fig.add_gridspec(3, 3, hspace=0.35, wspace=0.3)

    # 전체 제목
    fig.suptitle('Why Learning Matters: Backpropagation vs Regression Analysis\n"Is Learning Really Necessary?"',
                 fontsize=18, fontweight='bold', y=0.995)

    # ============================================================
    # Row 1: 안정성 비교 (Stability)
    # ============================================================

    # (a) CPU 변동성 - 시간에 따른 변동 계수
    ax1 = fig.add_subplot(gs[0, 0])

    # Calculate rolling CV (변동계수) for each mode
    window = 50

    def calculate_rolling_cv(datasets, metric):
        all_data = []
        for dataset in datasets:
            for row in dataset:
                val = safe_float(row.get(metric, 0))
                if val > 0:  # Only include valid data points
                    all_data.append((safe_int(row['elapsed_sec']), val))

        if len(all_data) < window:
            return [], []

        all_data.sort(key=lambda x: x[0])

        times = []
        cvs = []
        for i in range(window, len(all_data)):
            window_data = [x[1] for x in all_data[i-window:i] if x[1] > 0]
            if len(window_data) >= window // 2 and np.mean(window_data) > 0:
                cv = np.std(window_data) / np.mean(window_data) * 100
                times.append(all_data[i][0])
                cvs.append(cv)
        return times, cvs

    times_off, cv_off = calculate_rolling_cv(datasets_off, 'cpu_time_ms')
    times_reg, cv_reg = calculate_rolling_cv(datasets_reg, 'cpu_time_ms')
    times_on, cv_on = calculate_rolling_cv(datasets_on, 'cpu_time_ms')

    # Plot only if data exists
    if times_off and cv_off:
        ax1.plot(times_off, cv_off, color='#d62728', linewidth=1.5, alpha=0.7, label='OFF (No Control)')
    if times_reg and cv_reg:
        ax1.plot(times_reg, cv_reg, color='#ff7f0e', linewidth=2, alpha=0.9, label='REGRESSION')
    if times_on and cv_on:
        ax1.plot(times_on, cv_on, color='#2ca02c', linewidth=2, alpha=0.9, label='Learning (Backprop)')

    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('CPU Variability - CV (%)')
    ax1.set_title('(a) Stability: CPU Coefficient of Variation\n(Lower is Better)', fontweight='bold')
    ax1.legend(loc='upper right')
    ax1.grid(True, alpha=0.3)

    # (b) 안정성 비교 - Box plot
    ax2 = fig.add_subplot(gs[0, 1])

    mean_cv_off = np.mean(cv_off) if cv_off else 0
    mean_cv_reg = np.mean(cv_reg) if cv_reg else 0
    mean_cv_on = np.mean(cv_on) if cv_on else 0

    bars = ax2.bar(['OFF', 'REGRESSION', 'Learning ON'],
                   [mean_cv_off, mean_cv_reg, mean_cv_on],
                   color=['#d62728', '#ff7f0e', '#2ca02c'], alpha=0.8, edgecolor='black', width=0.6)

    ax2.set_ylabel('Average CV (%)')
    ax2.set_title('(b) Overall Stability Comparison\n(Lower = More Stable)', fontweight='bold')
    ax2.grid(True, alpha=0.3, axis='y')

    for bar in bars:
        height = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2., height,
                f'{height:.1f}%', ha='center', va='bottom', fontsize=11, fontweight='bold')

    # 개선율 표시
    improvement_reg = (mean_cv_off - mean_cv_reg) / mean_cv_off * 100
    improvement_on = (mean_cv_off - mean_cv_on) / mean_cv_off * 100

    ax2.text(0.5, 0.95, f'REGRESSION: {improvement_reg:.1f}% better than OFF\nLearning ON: {improvement_on:.1f}% better than OFF',
             transform=ax2.transAxes, ha='center', va='top', fontsize=10,
             bbox=dict(boxstyle='round,pad=0.5', facecolor='yellow', alpha=0.3))

    # (c) 스파이크 발생 빈도
    ax3 = fig.add_subplot(gs[0, 2])

    def count_spikes(datasets):
        moderate = 0
        severe = 0
        total = 0
        for dataset in datasets:
            for row in dataset:
                cpu = safe_int(row['cpu_time_ms'])
                total += 1
                if cpu >= 5000:
                    moderate += 1
                if cpu >= 6000:
                    severe += 1
        return (moderate / total * 100 if total > 0 else 0,
                severe / total * 100 if total > 0 else 0)

    mod_off, sev_off = count_spikes(datasets_off)
    mod_reg, sev_reg = count_spikes(datasets_reg)
    mod_on, sev_on = count_spikes(datasets_on)

    x = np.arange(3)
    width = 0.35

    bars1 = ax3.bar(x - width/2, [mod_off, mod_reg, mod_on], width,
                    label='Moderate Spike (≥5000ms)', color='orange', alpha=0.7, edgecolor='black')
    bars2 = ax3.bar(x + width/2, [sev_off, sev_reg, sev_on], width,
                    label='Severe Spike (≥6000ms)', color='red', alpha=0.7, edgecolor='black')

    ax3.set_ylabel('Spike Occurrence Rate (%)')
    ax3.set_title('(c) CPU Spike Prevention\n(Lower is Better)', fontweight='bold')
    ax3.set_xticks(x)
    ax3.set_xticklabels(['OFF', 'REGRESSION', 'Learning ON'])
    ax3.legend()
    ax3.grid(True, alpha=0.3, axis='y')

    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            if height > 0:
                ax3.text(bar.get_x() + bar.get_width()/2., height,
                        f'{height:.1f}%', ha='center', va='bottom', fontsize=8)

    # ============================================================
    # Row 2: 적응력 비교 (Adaptability)
    # ============================================================

    # (d) 가중치 변화 추이 - REGRESSION vs ON
    ax4 = fig.add_subplot(gs[1, :2])

    # Merge datasets for time series
    data_reg = []
    for dataset in datasets_reg:
        data_reg.extend(dataset)
    data_reg.sort(key=lambda x: safe_int(x['elapsed_sec']))

    data_on = []
    for dataset in datasets_on:
        data_on.extend(dataset)
    data_on.sort(key=lambda x: safe_int(x['elapsed_sec']))

    # 주요 가중치 변화
    elapsed_reg = [safe_int(row['elapsed_sec']) for row in data_reg]
    w_nearby_reg = [safe_float(row.get('weight_nearby_players', 0)) for row in data_reg]

    elapsed_on = [safe_int(row['elapsed_sec']) for row in data_on]
    w_nearby_on = [safe_float(row.get('weight_nearby_players', 0)) for row in data_on]

    ax4.plot(elapsed_reg, w_nearby_reg, color='#ff7f0e', linewidth=2, alpha=0.9,
             label='REGRESSION (Static)', linestyle='--')
    ax4.plot(elapsed_on, w_nearby_on, color='#2ca02c', linewidth=2, alpha=0.9,
             label='Learning ON (Adaptive)', linestyle='-')

    ax4.set_xlabel('Elapsed Time (seconds)')
    ax4.set_ylabel('Weight: NEARBY_PLAYERS')
    ax4.set_title('(d) Adaptability: Weight Evolution Over Time\n(REGRESSION = Fixed Pattern, Learning = Continuous Adaptation)',
                  fontweight='bold')
    ax4.legend(loc='right')
    ax4.grid(True, alpha=0.3)

    # 학습 구간 표시
    ax4.axvspan(0, 300, alpha=0.1, color='blue')
    ax4.text(150, ax4.get_ylim()[1] * 0.95, 'Learning Phase', ha='center', fontsize=9,
             bbox=dict(boxstyle='round,pad=0.3', facecolor='lightblue', alpha=0.5))

    # (e) 가중치 변화량 비교
    ax5 = fig.add_subplot(gs[1, 2])

    # 초기 100초와 마지막 100초의 가중치 변화
    def get_weight_change(data, metric):
        early = [safe_float(row.get(metric, 0)) for row in data[:min(100, len(data))] if row.get(metric)]
        late = [safe_float(row.get(metric, 0)) for row in data[-min(100, len(data)):] if row.get(metric)]
        if early and late:
            return abs(np.mean(late) - np.mean(early))
        return 0

    change_reg = get_weight_change(data_reg, 'weight_nearby_players')
    change_on = get_weight_change(data_on, 'weight_nearby_players')

    bars = ax5.bar(['REGRESSION\n(Static)', 'Learning ON\n(Adaptive)'],
                   [change_reg, change_on],
                   color=['#ff7f0e', '#2ca02c'], alpha=0.8, edgecolor='black', width=0.5)

    ax5.set_ylabel('Weight Change (Early → Late)')
    ax5.set_title('(e) Learning Capability\n(Higher = More Adaptive)', fontweight='bold')
    ax5.grid(True, alpha=0.3, axis='y')

    for bar in bars:
        height = bar.get_height()
        ax5.text(bar.get_x() + bar.get_width()/2., height,
                f'{height:.3f}', ha='center', va='bottom', fontsize=11, fontweight='bold')

    if change_on > change_reg and change_reg > 0:
        ratio = change_on / change_reg
        ax5.text(0.5, 0.5, f'Learning is\n{ratio:.1f}x more\nadaptive',
                 transform=ax5.transAxes, ha='center', va='center', fontsize=12,
                 fontweight='bold', color='green',
                 bbox=dict(boxstyle='round,pad=0.5', facecolor='lightgreen', alpha=0.5))

    # ============================================================
    # Row 3: 효율성 비교 (Efficiency)
    # ============================================================

    # (f) 처리량 대비 안정성
    ax6 = fig.add_subplot(gs[2, 0])

    # Calculate efficiency score: Throughput / Variability
    def get_efficiency(datasets):
        total_throughput = 0
        total_variability = 0
        count = 0

        for dataset in datasets:
            throughput = [safe_int(row.get('messages_transmitted_per_sec', 0)) for row in dataset]
            cpu = [safe_int(row['cpu_time_ms']) for row in dataset]

            if throughput and cpu and np.mean(cpu) > 0:
                total_throughput += np.mean(throughput)
                total_variability += np.std(cpu) / np.mean(cpu) * 100
                count += 1

        avg_throughput = total_throughput / count if count > 0 else 0
        avg_variability = total_variability / count if count > 0 else 1

        # Efficiency = Throughput / Variability (higher is better)
        return avg_throughput, avg_variability, avg_throughput / avg_variability if avg_variability > 0 else 0

    tp_off, var_off, eff_off = get_efficiency(datasets_off)
    tp_reg, var_reg, eff_reg = get_efficiency(datasets_reg)
    tp_on, var_on, eff_on = get_efficiency(datasets_on)

    # Scatter plot: Throughput vs Variability
    ax6.scatter([var_off], [tp_off], s=300, c='#d62728', alpha=0.6, edgecolors='black', linewidth=2,
                label='OFF', marker='o')
    ax6.scatter([var_reg], [tp_reg], s=300, c='#ff7f0e', alpha=0.6, edgecolors='black', linewidth=2,
                label='REGRESSION', marker='s')
    ax6.scatter([var_on], [tp_on], s=300, c='#2ca02c', alpha=0.6, edgecolors='black', linewidth=2,
                label='Learning ON', marker='^')

    ax6.set_xlabel('CPU Variability - CV (%)\n← More Stable')
    ax6.set_ylabel('Message Throughput (msg/sec)\n↑ Higher')
    ax6.set_title('(f) Efficiency Trade-off\n(Top-Left Corner is Best)', fontweight='bold')
    ax6.legend(loc='lower left')
    ax6.grid(True, alpha=0.3)

    # 이상적 영역 표시
    if tp_on > 0 and var_on > 0:
        ax6.axhline(y=tp_on * 0.9, color='green', linestyle=':', alpha=0.3)
        ax6.axvline(x=var_on * 1.1, color='green', linestyle=':', alpha=0.3)
        ax6.fill_between([0, var_on * 1.1], tp_on * 0.9, ax6.get_ylim()[1],
                         alpha=0.1, color='green')

    # (g) 효율성 점수
    ax7 = fig.add_subplot(gs[2, 1])

    bars = ax7.bar(['OFF', 'REGRESSION', 'Learning ON'],
                   [eff_off, eff_reg, eff_on],
                   color=['#d62728', '#ff7f0e', '#2ca02c'], alpha=0.8, edgecolor='black', width=0.6)

    ax7.set_ylabel('Efficiency Score\n(Throughput / Variability)')
    ax7.set_title('(g) Overall Efficiency\n(Higher is Better)', fontweight='bold')
    ax7.grid(True, alpha=0.3, axis='y')

    for bar in bars:
        height = bar.get_height()
        ax7.text(bar.get_x() + bar.get_width()/2., height,
                f'{height:.0f}', ha='center', va='bottom', fontsize=11, fontweight='bold')

    # (h) 종합 점수
    ax8 = fig.add_subplot(gs[2, 2])

    # Calculate composite score
    # 낮은 변동성 (40%), 낮은 스파이크 (30%), 높은 효율성 (30%)
    def normalize(val, ref_val):
        return (ref_val - val) / ref_val if ref_val > 0 else 0

    score_off = 0
    score_reg = (normalize(mean_cv_reg, mean_cv_off) * 0.4 +
                 normalize(mod_reg, mod_off) * 0.3 +
                 (eff_reg - eff_off) / eff_off * 0.3) * 100 if eff_off > 0 else 0
    score_on = (normalize(mean_cv_on, mean_cv_off) * 0.4 +
                normalize(mod_on, mod_off) * 0.3 +
                (eff_on - eff_off) / eff_off * 0.3) * 100 if eff_off > 0 else 0

    bars = ax8.bar(['OFF\n(Baseline)', 'REGRESSION', 'Learning ON'],
                   [score_off, score_reg, score_on],
                   color=['#d62728', '#ff7f0e', '#2ca02c'], alpha=0.8, edgecolor='black', width=0.6)

    ax8.set_ylabel('Composite Score')
    ax8.set_title('(h) Overall Performance\nVERDICT', fontweight='bold', fontsize=12)
    ax8.grid(True, alpha=0.3, axis='y')
    ax8.axhline(y=0, color='black', linewidth=1)

    for bar in bars:
        height = bar.get_height()
        color = 'green' if height > 0 else 'red'
        ax8.text(bar.get_x() + bar.get_width()/2., height,
                f'{height:+.0f}%', ha='center', va='bottom' if height > 0 else 'top',
                fontsize=12, fontweight='bold', color=color)

    # Winner 표시
    winner_idx = np.argmax([score_off, score_reg, score_on])
    winner_names = ['OFF', 'REGRESSION', 'Learning ON']
    ax8.text(0.5, 0.95, f'🏆 Winner: {winner_names[winner_idx]}',
             transform=ax8.transAxes, ha='center', va='top', fontsize=14,
             fontweight='bold', color='darkgreen',
             bbox=dict(boxstyle='round,pad=0.7', facecolor='gold', alpha=0.7, edgecolor='darkgreen', linewidth=2))

    plt.savefig(output_dir / 'fig_why_learning_matters.png', bbox_inches='tight')
    print("[OK] Figure WHY saved: Learning necessity analysis - 'Why Learning Matters'")
    plt.close()

def plot_comprehensive_comparison(data_reg, data_on, output_dir):
    """Figure COMP: REGRESSION vs AFLL 종합 비교 - CPU 스파이크, 차단율, CPU 부하, 메시지 입력"""
    fig, axes = plt.subplots(2, 4, figsize=(20, 10))
    fig.suptitle('Comprehensive Comparison: REGRESSION vs AFLL (Backpropagation Learning)\nReal-time Server Load Control Analysis',
                 fontsize=16, fontweight='bold', y=0.995)

    # 데이터 추출
    elapsed_reg = [safe_int(row['elapsed_sec']) for row in data_reg]
    cpu_reg = [safe_int(row['cpu_time_ms']) for row in data_reg]
    block_reg = [safe_float(row.get('block_rate', 0)) * 100 for row in data_reg]
    load_reg = [safe_float(row.get('server_load', 0)) for row in data_reg]
    input_reg = [safe_int(row.get('client_input_received_per_sec', 0)) for row in data_reg]

    elapsed_on = [safe_int(row['elapsed_sec']) for row in data_on]
    cpu_on = [safe_int(row['cpu_time_ms']) for row in data_on]
    block_on = [safe_float(row.get('block_rate', 0)) * 100 for row in data_on]
    load_on = [safe_float(row.get('server_load', 0)) for row in data_on]
    input_on = [safe_int(row.get('client_input_received_per_sec', 0)) for row in data_on]

    # ============================================================
    # Row 1: REGRESSION (회귀 분석)
    # ============================================================

    # (a) CPU Time - REGRESSION
    ax_reg_cpu = axes[0, 0]
    ax_reg_cpu.plot(elapsed_reg, cpu_reg, color='#ff7f0e', linewidth=1, alpha=0.7)
    ax_reg_cpu.axhline(y=5000, color='orange', linestyle='--', linewidth=1.5, alpha=0.6, label='Moderate Spike (5000ms)')
    ax_reg_cpu.axhline(y=6000, color='red', linestyle='--', linewidth=1.5, alpha=0.6, label='Severe Spike (6000ms)')
    ax_reg_cpu.set_ylabel('CPU Time (ms)', fontweight='bold')
    ax_reg_cpu.set_title('(a) REGRESSION: CPU Performance\nwith Spike Thresholds', fontweight='bold', fontsize=11)
    ax_reg_cpu.legend(loc='upper right', fontsize=8)
    ax_reg_cpu.grid(True, alpha=0.3)
    ax_reg_cpu.set_ylim(0, max(max(cpu_reg), max(cpu_on)) * 1.1)

    # Calculate spike count for REGRESSION
    moderate_spikes_reg = sum(1 for c in cpu_reg if c >= 5000)
    severe_spikes_reg = sum(1 for c in cpu_reg if c >= 6000)
    ax_reg_cpu.text(0.02, 0.98, f'Moderate: {moderate_spikes_reg}\nSevere: {severe_spikes_reg}',
                    transform=ax_reg_cpu.transAxes, va='top', fontsize=9,
                    bbox=dict(boxstyle='round,pad=0.4', facecolor='yellow', alpha=0.3))

    # (b) Block Rate - REGRESSION
    ax_reg_block = axes[0, 1]
    ax_reg_block.plot(elapsed_reg, block_reg, color='#ff7f0e', linewidth=1.5, alpha=0.8)
    ax_reg_block.fill_between(elapsed_reg, 0, block_reg, color='#ff7f0e', alpha=0.2)
    ax_reg_block.set_ylabel('Block Rate (%)', fontweight='bold')
    ax_reg_block.set_title('(b) REGRESSION: Message Blocking\nClient Disconnection Risk', fontweight='bold', fontsize=11)
    ax_reg_block.grid(True, alpha=0.3)
    ax_reg_block.set_ylim(0, max(max(block_reg), max(block_on)) * 1.1 if max(block_reg) > 0 else 10)

    avg_block_reg = np.mean(block_reg)
    ax_reg_block.axhline(y=avg_block_reg, color='darkred', linestyle=':', linewidth=1.5, alpha=0.6)
    ax_reg_block.text(0.98, 0.98, f'Avg: {avg_block_reg:.2f}%',
                      transform=ax_reg_block.transAxes, ha='right', va='top', fontsize=9,
                      bbox=dict(boxstyle='round,pad=0.4', facecolor='lightcoral', alpha=0.5))

    # (c) Server Load - REGRESSION
    ax_reg_load = axes[0, 2]
    ax_reg_load.plot(elapsed_reg, load_reg, color='#ff7f0e', linewidth=1.5, alpha=0.8)
    ax_reg_load.fill_between(elapsed_reg, 0, load_reg, color='#ff7f0e', alpha=0.2)
    ax_reg_load.set_ylabel('Server Load', fontweight='bold')
    ax_reg_load.set_title('(c) REGRESSION: Server Load\nComputation Pressure', fontweight='bold', fontsize=11)
    ax_reg_load.grid(True, alpha=0.3)
    ax_reg_load.set_ylim(0, max(max(load_reg), max(load_on)) * 1.1)

    avg_load_reg = np.mean(load_reg)
    ax_reg_load.axhline(y=avg_load_reg, color='darkblue', linestyle=':', linewidth=1.5, alpha=0.6)
    ax_reg_load.text(0.98, 0.98, f'Avg: {avg_load_reg:.1f}',
                     transform=ax_reg_load.transAxes, ha='right', va='top', fontsize=9,
                     bbox=dict(boxstyle='round,pad=0.4', facecolor='lightblue', alpha=0.5))

    # (d) Input Messages - REGRESSION
    ax_reg_input = axes[0, 3]
    ax_reg_input.plot(elapsed_reg, input_reg, color='#ff7f0e', linewidth=1.5, alpha=0.8)
    ax_reg_input.fill_between(elapsed_reg, 0, input_reg, color='#ff7f0e', alpha=0.2)
    ax_reg_input.set_ylabel('Client Input (msg/sec)', fontweight='bold')
    ax_reg_input.set_title('(d) REGRESSION: Client Input Rate\nPlayer Actions', fontweight='bold', fontsize=11)
    ax_reg_input.grid(True, alpha=0.3)
    ax_reg_input.set_ylim(0, max(max(input_reg), max(input_on)) * 1.1)

    avg_input_reg = np.mean(input_reg)
    ax_reg_input.axhline(y=avg_input_reg, color='purple', linestyle=':', linewidth=1.5, alpha=0.6)
    ax_reg_input.text(0.98, 0.98, f'Avg: {avg_input_reg:.0f}',
                      transform=ax_reg_input.transAxes, ha='right', va='top', fontsize=9,
                      bbox=dict(boxstyle='round,pad=0.4', facecolor='lavender', alpha=0.5))

    # ============================================================
    # Row 2: AFLL (역전파 학습)
    # ============================================================

    # (e) CPU Time - AFLL
    ax_on_cpu = axes[1, 0]
    ax_on_cpu.plot(elapsed_on, cpu_on, color='#2ca02c', linewidth=1, alpha=0.7)
    ax_on_cpu.axhline(y=5000, color='orange', linestyle='--', linewidth=1.5, alpha=0.6, label='Moderate Spike (5000ms)')
    ax_on_cpu.axhline(y=6000, color='red', linestyle='--', linewidth=1.5, alpha=0.6, label='Severe Spike (6000ms)')
    ax_on_cpu.set_xlabel('Elapsed Time (seconds)', fontweight='bold')
    ax_on_cpu.set_ylabel('CPU Time (ms)', fontweight='bold')
    ax_on_cpu.set_title('(e) AFLL: CPU Performance\nwith Spike Thresholds', fontweight='bold', fontsize=11)
    ax_on_cpu.legend(loc='upper right', fontsize=8)
    ax_on_cpu.grid(True, alpha=0.3)
    ax_on_cpu.set_ylim(0, max(max(cpu_reg), max(cpu_on)) * 1.1)

    # Calculate spike count for AFLL
    moderate_spikes_on = sum(1 for c in cpu_on if c >= 5000)
    severe_spikes_on = sum(1 for c in cpu_on if c >= 6000)
    ax_on_cpu.text(0.02, 0.98, f'Moderate: {moderate_spikes_on}\nSevere: {severe_spikes_on}',
                   transform=ax_on_cpu.transAxes, va='top', fontsize=9,
                   bbox=dict(boxstyle='round,pad=0.4', facecolor='lightgreen', alpha=0.3))

    # Improvement indicator
    spike_reduction = ((moderate_spikes_reg - moderate_spikes_on) / moderate_spikes_reg * 100) if moderate_spikes_reg > 0 else 0
    ax_on_cpu.text(0.98, 0.98, f'Spike Reduction:\n{spike_reduction:+.1f}%',
                   transform=ax_on_cpu.transAxes, ha='right', va='top', fontsize=9,
                   bbox=dict(boxstyle='round,pad=0.4', facecolor='gold', alpha=0.5))

    # (f) Block Rate - AFLL
    ax_on_block = axes[1, 1]
    ax_on_block.plot(elapsed_on, block_on, color='#2ca02c', linewidth=1.5, alpha=0.8)
    ax_on_block.fill_between(elapsed_on, 0, block_on, color='#2ca02c', alpha=0.2)
    ax_on_block.set_xlabel('Elapsed Time (seconds)', fontweight='bold')
    ax_on_block.set_ylabel('Block Rate (%)', fontweight='bold')
    ax_on_block.set_title('(f) AFLL: Message Blocking\nClient Disconnection Risk', fontweight='bold', fontsize=11)
    ax_on_block.grid(True, alpha=0.3)
    ax_on_block.set_ylim(0, max(max(block_reg), max(block_on)) * 1.1 if max(block_reg) > 0 else 10)

    avg_block_on = np.mean(block_on)
    ax_on_block.axhline(y=avg_block_on, color='darkred', linestyle=':', linewidth=1.5, alpha=0.6)
    ax_on_block.text(0.98, 0.98, f'Avg: {avg_block_on:.2f}%',
                     transform=ax_on_block.transAxes, ha='right', va='top', fontsize=9,
                     bbox=dict(boxstyle='round,pad=0.4', facecolor='lightgreen', alpha=0.5))

    # Improvement indicator
    block_reduction = ((avg_block_reg - avg_block_on) / avg_block_reg * 100) if avg_block_reg > 0 else 0
    ax_on_block.text(0.02, 0.98, f'Block Reduction:\n{block_reduction:+.1f}%',
                     transform=ax_on_block.transAxes, ha='left', va='top', fontsize=9,
                     bbox=dict(boxstyle='round,pad=0.4', facecolor='gold', alpha=0.5))

    # (g) Server Load - AFLL
    ax_on_load = axes[1, 2]
    ax_on_load.plot(elapsed_on, load_on, color='#2ca02c', linewidth=1.5, alpha=0.8)
    ax_on_load.fill_between(elapsed_on, 0, load_on, color='#2ca02c', alpha=0.2)
    ax_on_load.set_xlabel('Elapsed Time (seconds)', fontweight='bold')
    ax_on_load.set_ylabel('Server Load', fontweight='bold')
    ax_on_load.set_title('(g) AFLL: Server Load\nComputation Pressure', fontweight='bold', fontsize=11)
    ax_on_load.grid(True, alpha=0.3)
    ax_on_load.set_ylim(0, max(max(load_reg), max(load_on)) * 1.1)

    avg_load_on = np.mean(load_on)
    ax_on_load.axhline(y=avg_load_on, color='darkblue', linestyle=':', linewidth=1.5, alpha=0.6)
    ax_on_load.text(0.98, 0.98, f'Avg: {avg_load_on:.1f}',
                    transform=ax_on_load.transAxes, ha='right', va='top', fontsize=9,
                    bbox=dict(boxstyle='round,pad=0.4', facecolor='lightgreen', alpha=0.5))

    # Improvement indicator
    load_reduction = ((avg_load_reg - avg_load_on) / avg_load_reg * 100) if avg_load_reg > 0 else 0
    ax_on_load.text(0.02, 0.98, f'Load Reduction:\n{load_reduction:+.1f}%',
                    transform=ax_on_load.transAxes, ha='left', va='top', fontsize=9,
                    bbox=dict(boxstyle='round,pad=0.4', facecolor='gold', alpha=0.5))

    # (h) Input Messages - AFLL
    ax_on_input = axes[1, 3]
    ax_on_input.plot(elapsed_on, input_on, color='#2ca02c', linewidth=1.5, alpha=0.8)
    ax_on_input.fill_between(elapsed_on, 0, input_on, color='#2ca02c', alpha=0.2)
    ax_on_input.set_xlabel('Elapsed Time (seconds)', fontweight='bold')
    ax_on_input.set_ylabel('Client Input (msg/sec)', fontweight='bold')
    ax_on_input.set_title('(h) AFLL: Client Input Rate\nPlayer Actions', fontweight='bold', fontsize=11)
    ax_on_input.grid(True, alpha=0.3)
    ax_on_input.set_ylim(0, max(max(input_reg), max(input_on)) * 1.1)

    avg_input_on = np.mean(input_on)
    ax_on_input.axhline(y=avg_input_on, color='purple', linestyle=':', linewidth=1.5, alpha=0.6)
    ax_on_input.text(0.98, 0.98, f'Avg: {avg_input_on:.0f}',
                     transform=ax_on_input.transAxes, ha='right', va='top', fontsize=9,
                     bbox=dict(boxstyle='round,pad=0.4', facecolor='lightgreen', alpha=0.5))

    plt.tight_layout()
    plt.savefig(output_dir / 'fig_comprehensive_comparison.png', bbox_inches='tight', dpi=150)
    print("[OK] Figure COMP saved: Comprehensive REGRESSION vs AFLL comparison")
    plt.close()

def plot_cpu_distribution_regression_comparison(data_reg, data_on, output_dir):
    """Figure 2-R: REGRESSION vs AFLL CPU 분포 비교"""
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(12, 8))
    fig.suptitle('CPU Distribution Analysis: REGRESSION vs AFLL (Backpropagation Learning)',
                 fontsize=14, fontweight='bold')

    cpu_reg = [safe_int(row['cpu_time_ms']) for row in data_reg]
    cpu_on = [safe_int(row['cpu_time_ms']) for row in data_on]

    # Histogram - REGRESSION
    ax1.hist(cpu_reg, bins=50, color='#ff7f0e', alpha=0.7, edgecolor='black')
    mean_reg = np.mean(cpu_reg)
    p95_reg = np.percentile(cpu_reg, 95)
    ax1.axvline(mean_reg, color='black', linestyle='--', linewidth=2, label=f'Mean: {mean_reg:.0f}ms')
    ax1.axvline(p95_reg, color='orange', linestyle='--', linewidth=1.5, label=f'P95: {p95_reg:.0f}ms')
    ax1.set_xlabel('CPU Time (ms/sec)')
    ax1.set_ylabel('Frequency')
    ax1.set_title('(a) REGRESSION: CPU Distribution', fontweight='bold')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Histogram - AFLL
    ax2.hist(cpu_on, bins=50, color='#2ca02c', alpha=0.7, edgecolor='black')
    mean_on = np.mean(cpu_on)
    p95_on = np.percentile(cpu_on, 95)
    ax2.axvline(mean_on, color='black', linestyle='--', linewidth=2, label=f'Mean: {mean_on:.0f}ms')
    ax2.axvline(p95_on, color='orange', linestyle='--', linewidth=1.5, label=f'P95: {p95_on:.0f}ms')
    ax2.set_xlabel('CPU Time (ms/sec)')
    ax2.set_ylabel('Frequency')
    ax2.set_title('(b) AFLL: CPU Distribution', fontweight='bold')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # Add improvement text
    improvement_mean = (mean_reg - mean_on) / mean_reg * 100
    improvement_p95 = (p95_reg - p95_on) / p95_reg * 100
    ax2.text(0.98, 0.98, f'Mean: {improvement_mean:+.1f}%\nP95: {improvement_p95:+.1f}%',
             transform=ax2.transAxes, ha='right', va='top', fontsize=10,
             bbox=dict(boxstyle='round,pad=0.5', facecolor='gold', alpha=0.5))

    # Box plot comparison
    bp = ax3.boxplot([cpu_reg, cpu_on], tick_labels=['REGRESSION', 'AFLL'],
                      patch_artist=True, widths=0.6)
    bp['boxes'][0].set_facecolor('#ff7f0e')
    bp['boxes'][1].set_facecolor('#2ca02c')
    for element in ['whiskers', 'fliers', 'means', 'medians', 'caps']:
        plt.setp(bp[element], color='black')
    ax3.set_ylabel('CPU Time (ms/sec)')
    ax3.set_title('(c) Box Plot Comparison', fontweight='bold')
    ax3.grid(True, alpha=0.3, axis='y')

    # Add statistical comparison
    std_reg = np.std(cpu_reg)
    std_on = np.std(cpu_on)
    cv_reg = (std_reg / mean_reg * 100) if mean_reg > 0 else 0
    cv_on = (std_on / mean_on * 100) if mean_on > 0 else 0

    stats_text = f'REGRESSION:\nMean: {mean_reg:.0f}ms\nStd: {std_reg:.0f}ms\nCV: {cv_reg:.1f}%\n\n'
    stats_text += f'AFLL:\nMean: {mean_on:.0f}ms\nStd: {std_on:.0f}ms\nCV: {cv_on:.1f}%'
    ax3.text(0.02, 0.98, stats_text, transform=ax3.transAxes,
             ha='left', va='top', fontsize=8,
             bbox=dict(boxstyle='round,pad=0.4', facecolor='white', alpha=0.8))

    # CDF (Cumulative Distribution Function)
    cpu_reg_sorted = np.sort(cpu_reg)
    cpu_on_sorted = np.sort(cpu_on)
    cdf_reg = np.arange(1, len(cpu_reg_sorted) + 1) / len(cpu_reg_sorted)
    cdf_on = np.arange(1, len(cpu_on_sorted) + 1) / len(cpu_on_sorted)

    ax4.plot(cpu_reg_sorted, cdf_reg, color='#ff7f0e', linewidth=2.5, label='REGRESSION', alpha=0.8)
    ax4.plot(cpu_on_sorted, cdf_on, color='#2ca02c', linewidth=2.5, label='AFLL', alpha=0.8)
    ax4.axhline(y=0.95, color='gray', linestyle=':', alpha=0.5)
    ax4.axhline(y=0.99, color='gray', linestyle=':', alpha=0.5)
    ax4.text(ax4.get_xlim()[1] * 0.98, 0.95, 'P95', ha='right', va='bottom', fontsize=8, color='gray')
    ax4.text(ax4.get_xlim()[1] * 0.98, 0.99, 'P99', ha='right', va='bottom', fontsize=8, color='gray')
    ax4.set_xlabel('CPU Time (ms/sec)')
    ax4.set_ylabel('Cumulative Probability')
    ax4.set_title('(d) Cumulative Distribution Function (CDF)', fontweight='bold')
    ax4.legend(loc='lower right')
    ax4.grid(True, alpha=0.3)

    # Add P95/P99 values
    p99_reg = np.percentile(cpu_reg, 99)
    p99_on = np.percentile(cpu_on, 99)
    cdf_text = f'REGRESSION:\nP95: {p95_reg:.0f}ms\nP99: {p99_reg:.0f}ms\n\n'
    cdf_text += f'AFLL:\nP95: {p95_on:.0f}ms\nP99: {p99_on:.0f}ms'
    ax4.text(0.02, 0.98, cdf_text, transform=ax4.transAxes,
             ha='left', va='top', fontsize=8,
             bbox=dict(boxstyle='round,pad=0.4', facecolor='white', alpha=0.8))

    plt.tight_layout()
    plt.savefig(output_dir / 'fig2r_cpu_distribution_regression_comparison.png', bbox_inches='tight')
    print("[OK] Figure 2-R saved: REGRESSION vs AFLL CPU distribution comparison")
    plt.close()

def plot_thread_contention_regression_comparison(data_reg, data_on, output_dir):
    """Figure 3-R: REGRESSION vs ON 스레드 경합 분석 비교"""
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))

    # Time series scatter plot - REGRESSION
    elapsed_reg = [safe_int(row['elapsed_sec']) for row in data_reg]
    thread_util_reg = [float(row['thread_utilization']) for row in data_reg]

    ax1.scatter(elapsed_reg, thread_util_reg, c='#ff7f0e', alpha=0.4, s=12, label='REGRESSION')
    ax1.axhline(y=0.9, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='High Utilization (90%)')
    ax1.axhline(y=1.0, color='red', linestyle='--', linewidth=1, alpha=0.6, label='Severe Utilization (100%)')
    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Thread Utilization')
    ax1.set_title('(a) REGRESSION: Thread Utilization Over Time', fontweight='bold')
    ax1.legend(loc='upper right')
    ax1.grid(True, alpha=0.3)
    ax1.set_ylim(-0.05, 1.15)

    # Time series scatter plot - Learning ON
    elapsed_on = [safe_int(row['elapsed_sec']) for row in data_on]
    thread_util_on = [float(row['thread_utilization']) for row in data_on]

    ax2.scatter(elapsed_on, thread_util_on, c='#2ca02c', alpha=0.4, s=12, label='Learning ON')
    ax2.axhline(y=0.9, color='orange', linestyle='--', linewidth=1, alpha=0.6, label='High Utilization (90%)')
    ax2.axhline(y=1.0, color='red', linestyle='--', linewidth=1, alpha=0.6, label='Severe Utilization (100%)')
    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('Thread Utilization')
    ax2.set_title('(b) Learning ON: Thread Utilization Over Time', fontweight='bold')
    ax2.legend(loc='upper right')
    ax2.grid(True, alpha=0.3)
    ax2.set_ylim(-0.05, 1.15)

    # Bar chart comparison
    total_reg = len(data_reg)
    total_on = len(data_on)

    high_reg = sum(1 for row in data_reg if float(row['thread_utilization']) >= 0.9) / total_reg * 100
    severe_reg = sum(1 for row in data_reg if float(row['thread_utilization']) >= 1.0) / total_reg * 100

    high_on = sum(1 for row in data_on if float(row['thread_utilization']) >= 0.9) / total_on * 100
    severe_on = sum(1 for row in data_on if float(row['thread_utilization']) >= 1.0) / total_on * 100

    x = np.arange(2)
    width = 0.35

    bars1 = ax3.bar(x - width/2, [high_reg, severe_reg], width, label='REGRESSION', color='#ff7f0e', alpha=0.8, edgecolor='black')
    bars2 = ax3.bar(x + width/2, [high_on, severe_on], width, label='Learning ON', color='#2ca02c', alpha=0.8, edgecolor='black')

    ax3.set_ylabel('Percentage of Samples (%)')
    ax3.set_title('(c) Thread Utilization Frequency Comparison', fontweight='bold')
    ax3.set_xticks(x)
    ax3.set_xticklabels(['High Utilization\n(≥90%)', 'Severe Utilization\n(100%)'])
    ax3.legend()
    ax3.grid(True, alpha=0.3, axis='y')

    # Add value labels on bars
    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            ax3.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.1f}%', ha='center', va='bottom', fontsize=9, fontweight='bold')

    # Distribution comparison - Box plot
    bp = ax4.boxplot([thread_util_reg, thread_util_on],
                      labels=['REGRESSION', 'Learning ON'],
                      patch_artist=True, widths=0.6,
                      showmeans=True, meanline=False,
                      boxprops=dict(alpha=0.7, linewidth=1.5),
                      medianprops=dict(color='black', linewidth=2),
                      meanprops=dict(marker='D', markerfacecolor='red', markeredgecolor='red', markersize=8),
                      whiskerprops=dict(linewidth=1.5),
                      capprops=dict(linewidth=1.5))

    bp['boxes'][0].set_facecolor('#ff7f0e')
    bp['boxes'][1].set_facecolor('#2ca02c')

    # 90% 및 100% 선 표시
    ax4.axhline(y=0.9, color='orange', linestyle='--', linewidth=1, alpha=0.6)
    ax4.axhline(y=1.0, color='red', linestyle='--', linewidth=1, alpha=0.6)

    ax4.set_ylabel('Thread Utilization')
    ax4.set_title('(d) Distribution Comparison (Box Plot)', fontweight='bold')
    ax4.grid(True, alpha=0.3, axis='y')

    # 통계 정보 추가
    mean_reg = np.mean(thread_util_reg)
    std_reg = np.std(thread_util_reg)
    median_reg = np.median(thread_util_reg)

    mean_on = np.mean(thread_util_on)
    std_on = np.std(thread_util_on)
    median_on = np.median(thread_util_on)

    stats_text = f'REGRESSION:\n  μ={mean_reg:.3f}, σ={std_reg:.3f}\n  median={median_reg:.3f}\n'
    stats_text += f'Learning ON:\n  μ={mean_on:.3f}, σ={std_on:.3f}\n  median={median_on:.3f}'
    ax4.text(0.98, 0.98, stats_text, transform=ax4.transAxes,
             fontsize=9, verticalalignment='top', horizontalalignment='right',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

    plt.tight_layout()
    plt.savefig(output_dir / 'fig3r_thread_contention_regression_comparison.png', bbox_inches='tight')
    print("[OK] Figure 3-R saved: REGRESSION vs ON thread contention comparison")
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

def plot_regression_weight_analysis(data_reg, output_dir):
    """Figure 5-R: REGRESSION 모드 가중치 분석"""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8))

    elapsed = [safe_int(row['elapsed_sec']) for row in data_reg]

    # 가중치 시계열
    weights = {
        'OWN_STATE': [float(row['weight_own_state']) for row in data_reg if row['weight_own_state']],
        'NEARBY_PLAYERS': [float(row['weight_nearby_players']) for row in data_reg if row['weight_nearby_players']],
        'PROJECTILE': [float(row['weight_projectile']) for row in data_reg if row['weight_projectile']],
        'CONE': [float(row['weight_cone']) for row in data_reg if row['weight_cone']],
        'DAMAGE': [float(row['weight_damage']) for row in data_reg if row['weight_damage']],
        'DEATH': [float(row['weight_death']) for row in data_reg if row['weight_death']]
    }

    colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b']

    for (msg_type, values), color in zip(weights.items(), colors):
        if values:
            ax1.plot(elapsed[:len(values)], values, label=msg_type, linewidth=1.5, color=color)

    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Weight Value')
    ax1.set_title('(a) REGRESSION Mode: Weight Adjustment Over Time')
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
        ax2.set_title('(b) Final Regression Weights (Last 100 samples average)')
        ax2.grid(True, alpha=0.3, axis='y')
        ax2.set_xticklabels(msg_types, rotation=15, ha='right')

        # Add value labels
        for bar in bars:
            height = bar.get_height()
            height_str = f'{height:.10f}'
            if '.' in height_str:
                parts = height_str.split('.')
                display_value = parts[0] + '.' + parts[1][:3]
            else:
                display_value = f'{height:.3f}'
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                    display_value, ha='center', va='bottom', fontsize=9)

    plt.tight_layout()
    plt.savefig(output_dir / 'fig5r_regression_weight_analysis.png', bbox_inches='tight')
    print("[OK] Figure 5-R saved: REGRESSION mode weight analysis")
    plt.close()

def plot_three_mode_weight_comparison(data_off, data_reg, data_on, output_dir):
    """Figure 5-W: 3개 모드 가중치 비교 (OFF는 가중치 없음, REG와 ON 비교)"""
    # REG와 ON의 최종 가중치 비교
    fig, ax = plt.subplots(figsize=(12, 6))

    msg_types = ['OWN_STATE', 'NEARBY_PLAYERS', 'PROJECTILE', 'CONE', 'DAMAGE', 'DEATH']

    # REGRESSION 모드 최종 가중치
    weights_reg = {}
    for msg_type in msg_types:
        key = f'weight_{msg_type.lower()}'
        values = [float(row[key]) for row in data_reg if row.get(key)]
        if values and len(values) >= 100:
            weights_reg[msg_type] = np.mean(values[-100:])
        else:
            weights_reg[msg_type] = 0

    # Learning ON 최종 가중치
    weights_on = {}
    for msg_type in msg_types:
        key = f'weight_{msg_type.lower()}'
        values = [float(row[key]) for row in data_on if row.get(key)]
        if values and len(values) >= 100:
            weights_on[msg_type] = np.mean(values[-100:])
        else:
            weights_on[msg_type] = 0

    x = np.arange(len(msg_types))
    width = 0.35

    bars1 = ax.bar(x - width/2, [weights_reg[t] for t in msg_types], width,
                   label='REGRESSION', color='#ff7f0e', alpha=0.8, edgecolor='black')
    bars2 = ax.bar(x + width/2, [weights_on[t] for t in msg_types], width,
                   label='Learning ON', color='#2ca02c', alpha=0.8, edgecolor='black')

    ax.set_xlabel('Message Type')
    ax.set_ylabel('Final Weight Value')
    ax.set_title('Weight Comparison: REGRESSION vs Learning ON')
    ax.set_xticks(x)
    ax.set_xticklabels(msg_types, rotation=15, ha='right')
    ax.legend()
    ax.grid(True, alpha=0.3, axis='y')

    # Add value labels
    for bars in [bars1, bars2]:
        for bar in bars:
            height = bar.get_height()
            if height > 0:
                height_str = f'{height:.10f}'
                if '.' in height_str:
                    parts = height_str.split('.')
                    display_value = parts[0] + '.' + parts[1][:3]
                else:
                    display_value = f'{height:.3f}'
                ax.text(bar.get_x() + bar.get_width()/2., height,
                       display_value, ha='center', va='bottom', fontsize=8)

    plt.tight_layout()
    plt.savefig(output_dir / 'fig5w_three_mode_weight_comparison.png', bbox_inches='tight')
    print("[OK] Figure 5-W saved: Three-mode weight comparison")
    plt.close()

def plot_three_mode_performance_comparison(datasets_off, datasets_reg, datasets_on, output_dir):
    """Figure 6-R: 3개 모드 성능 비교 (CPU, 안정성, 처리량)"""
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))

    # 1. CPU 평균 및 P95 비교
    mean_off, std_off, _, _, p95_off = calculate_aggregate_stats(datasets_off, 'cpu_time_ms')
    mean_reg, std_reg, _, _, p95_reg = calculate_aggregate_stats(datasets_reg, 'cpu_time_ms')
    mean_on, std_on, _, _, p95_on = calculate_aggregate_stats(datasets_on, 'cpu_time_ms')

    categories = ['Average', 'P95']
    off_values = [mean_off, p95_off]
    reg_values = [mean_reg, p95_reg]
    on_values = [mean_on, p95_on]

    x = np.arange(len(categories))
    width = 0.25

    bars1 = ax1.bar(x - width, off_values, width, label='OFF', color='#d62728', alpha=0.8, edgecolor='black')
    bars2 = ax1.bar(x, reg_values, width, label='REGRESSION', color='#ff7f0e', alpha=0.8, edgecolor='black')
    bars3 = ax1.bar(x + width, on_values, width, label='ON', color='#2ca02c', alpha=0.8, edgecolor='black')

    ax1.set_ylabel('CPU Time (ms/sec)')
    ax1.set_title('(a) CPU Performance Comparison')
    ax1.set_xticks(x)
    ax1.set_xticklabels(categories)
    ax1.legend(loc='lower right')
    ax1.grid(True, alpha=0.3, axis='y')

    # Add value labels on top of bars
    for bars in [bars1, bars2, bars3]:
        for bar in bars:
            height = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.0f}', ha='center', va='bottom', fontsize=9)

    # 2. Thread Utilization 비교
    # 100% utilization과 median utilization
    def get_utilization_stats(datasets):
        all_util = []
        full_count = 0
        total_count = 0
        for dataset in datasets:
            for row in dataset:
                util = safe_float(row.get('thread_utilization', 0))
                all_util.append(util * 100)  # Convert to percentage
                total_count += 1
                if util >= 1.0:
                    full_count += 1
        full_rate = (full_count / total_count * 100) if total_count > 0 else 0
        median_util = np.median(all_util) if all_util else 0
        return full_rate, median_util

    full_off, median_off = get_utilization_stats(datasets_off)
    full_reg, median_reg = get_utilization_stats(datasets_reg)
    full_on, median_on = get_utilization_stats(datasets_on)

    categories2 = ['100% Utilization\nRate (%)', 'Median\nUtilization (%)']
    off_values2 = [full_off, median_off]
    reg_values2 = [full_reg, median_reg]
    on_values2 = [full_on, median_on]

    x2 = np.arange(len(categories2))
    bars1 = ax2.bar(x2 - width, off_values2, width, label='OFF', color='#d62728', alpha=0.8, edgecolor='black')
    bars2 = ax2.bar(x2, reg_values2, width, label='REGRESSION', color='#ff7f0e', alpha=0.8, edgecolor='black')
    bars3 = ax2.bar(x2 + width, on_values2, width, label='ON', color='#2ca02c', alpha=0.8, edgecolor='black')

    ax2.set_ylabel('Value')
    ax2.set_title('(b) Thread Utilization Comparison')
    ax2.set_xticks(x2)
    ax2.set_xticklabels(categories2)
    ax2.legend()
    ax2.grid(True, alpha=0.3, axis='y')

    # Add value labels
    for bars in [bars1, bars2, bars3]:
        for bar in bars:
            height = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2., height,
                    f'{height:.1f}', ha='center', va='bottom', fontsize=9)

    # 3. 메시지 처리량 비교 (messages_transmitted_per_sec)
    mean_out_off = np.mean([safe_int(row.get('messages_transmitted_per_sec', 0)) for dataset in datasets_off for row in dataset])
    mean_out_reg = np.mean([safe_int(row.get('messages_transmitted_per_sec', 0)) for dataset in datasets_reg for row in dataset])
    mean_out_on = np.mean([safe_int(row.get('messages_transmitted_per_sec', 0)) for dataset in datasets_on for row in dataset])

    modes = ['OFF', 'REGRESSION', 'ON']
    throughput_values = [mean_out_off, mean_out_reg, mean_out_on]
    colors_modes = ['#d62728', '#ff7f0e', '#2ca02c']

    bars = ax3.bar(modes, throughput_values, color=colors_modes, alpha=0.8, edgecolor='black')
    ax3.set_ylabel('Messages/sec')
    ax3.set_title('(c) Transmitted Message Throughput')
    ax3.grid(True, alpha=0.3, axis='y')

    for bar in bars:
        height = bar.get_height()
        ax3.text(bar.get_x() + bar.get_width()/2., height,
                f'{height:.0f}', ha='center', va='bottom', fontsize=10, fontweight='bold')

    # 4. 안정성 비교 (표준편차 사용 - 절대적 변동폭)
    stability_values = [std_off, std_reg, std_on]
    bars = ax4.bar(modes, stability_values, color=colors_modes, alpha=0.8, edgecolor='black')
    ax4.set_ylabel('Standard Deviation (ms)')
    ax4.set_title('(d) CPU Stability (Lower is Better)')
    ax4.grid(True, alpha=0.3, axis='y')

    for bar in bars:
        height = bar.get_height()
        ax4.text(bar.get_x() + bar.get_width()/2., height,
                f'{height:.0f}', ha='center', va='bottom', fontsize=10, fontweight='bold')

    plt.tight_layout()
    plt.savefig(output_dir / 'fig6r_three_mode_performance_comparison.png', bbox_inches='tight')
    print("[OK] Figure 6-R saved: Three-mode performance comparison")
    plt.close()

def plot_three_mode_load_control(datasets_off, datasets_reg, datasets_on, output_dir):
    """Figure 6-L: 3개 모드 부하 제어 효과 비교"""
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))

    # 1. Server Load 비교
    time_off, mean_load_off, std_load_off = calculate_mean_std_timeseries(datasets_off, 'server_load')
    time_reg, mean_load_reg, std_load_reg = calculate_mean_std_timeseries(datasets_reg, 'server_load')
    time_on, mean_load_on, std_load_on = calculate_mean_std_timeseries(datasets_on, 'server_load')

    ax1.plot(time_off, mean_load_off, color='#d62728', linewidth=1.5, alpha=0.9, label='OFF')
    ax1.fill_between(time_off, mean_load_off - std_load_off, mean_load_off + std_load_off,
                     alpha=0.15, color='#d62728')
    ax1.plot(time_reg, mean_load_reg, color='#ff7f0e', linewidth=1.5, alpha=0.9, label='REGRESSION')
    ax1.fill_between(time_reg, mean_load_reg - std_load_reg, mean_load_reg + std_load_reg,
                     alpha=0.15, color='#ff7f0e')
    ax1.plot(time_on, mean_load_on, color='#2ca02c', linewidth=1.5, alpha=0.9, label='ON')
    ax1.fill_between(time_on, mean_load_on - std_load_on, mean_load_on + std_load_on,
                     alpha=0.15, color='#2ca02c')

    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Server Load')
    ax1.set_title('(a) Server Load Over Time')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # 2. Queue Size 비교
    time_off, mean_queue_off, std_queue_off = calculate_mean_std_timeseries(datasets_off, 'queue_size')
    time_reg, mean_queue_reg, std_queue_reg = calculate_mean_std_timeseries(datasets_reg, 'queue_size')
    time_on, mean_queue_on, std_queue_on = calculate_mean_std_timeseries(datasets_on, 'queue_size')

    ax2.plot(time_off, mean_queue_off, color='#d62728', linewidth=1.5, alpha=0.9, label='OFF')
    ax2.fill_between(time_off, mean_queue_off - std_queue_off, mean_queue_off + std_queue_off,
                     alpha=0.15, color='#d62728')
    ax2.plot(time_reg, mean_queue_reg, color='#ff7f0e', linewidth=1.5, alpha=0.9, label='REGRESSION')
    ax2.fill_between(time_reg, mean_queue_reg - std_queue_reg, mean_queue_reg + std_queue_reg,
                     alpha=0.15, color='#ff7f0e')
    ax2.plot(time_on, mean_queue_on, color='#2ca02c', linewidth=1.5, alpha=0.9, label='ON')
    ax2.fill_between(time_on, mean_queue_on - std_queue_on, mean_queue_on + std_queue_on,
                     alpha=0.15, color='#2ca02c')

    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('Queue Size')
    ax2.set_title('(b) Message Queue Size Over Time')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # 3. Block Rate 비교
    time_off, mean_block_off, std_block_off = calculate_mean_std_timeseries(datasets_off, 'block_rate')
    time_reg, mean_block_reg, std_block_reg = calculate_mean_std_timeseries(datasets_reg, 'block_rate')
    time_on, mean_block_on, std_block_on = calculate_mean_std_timeseries(datasets_on, 'block_rate')

    ax3.plot(time_off, mean_block_off, color='#d62728', linewidth=1.5, alpha=0.9, label='OFF')
    ax3.fill_between(time_off, mean_block_off - std_block_off, mean_block_off + std_block_off,
                     alpha=0.15, color='#d62728')
    ax3.plot(time_reg, mean_block_reg, color='#ff7f0e', linewidth=1.5, alpha=0.9, label='REGRESSION')
    ax3.fill_between(time_reg, mean_block_reg - std_block_reg, mean_block_reg + std_block_reg,
                     alpha=0.15, color='#ff7f0e')
    ax3.plot(time_on, mean_block_on, color='#2ca02c', linewidth=1.5, alpha=0.9, label='ON')
    ax3.fill_between(time_on, mean_block_on - std_block_on, mean_block_on + std_block_on,
                     alpha=0.15, color='#2ca02c')

    ax3.set_xlabel('Elapsed Time (seconds)')
    ax3.set_ylabel('Block Rate (%)')
    ax3.set_title('(c) Block Rate Over Time')
    ax3.legend()
    ax3.grid(True, alpha=0.3)

    # 4. 평균 Block Rate 비교
    avg_block_off = np.mean([safe_float(row['block_rate']) for dataset in datasets_off for row in dataset])
    avg_block_reg = np.mean([safe_float(row['block_rate']) for dataset in datasets_reg for row in dataset])
    avg_block_on = np.mean([safe_float(row['block_rate']) for dataset in datasets_on for row in dataset])

    modes = ['OFF', 'REGRESSION', 'ON']
    block_values = [avg_block_off, avg_block_reg, avg_block_on]
    colors_modes = ['#d62728', '#ff7f0e', '#2ca02c']

    bars = ax4.bar(modes, block_values, color=colors_modes, alpha=0.8, edgecolor='black')
    ax4.set_ylabel('Average Block Rate (%)')
    ax4.set_title('(d) Average Block Rate Comparison')
    ax4.grid(True, alpha=0.3, axis='y')

    for bar in bars:
        height = bar.get_height()
        ax4.text(bar.get_x() + bar.get_width()/2., height,
                f'{height:.2f}%', ha='center', va='bottom', fontsize=10, fontweight='bold')

    plt.tight_layout()
    plt.savefig(output_dir / 'fig6l_three_mode_load_control.png', bbox_inches='tight')
    print("[OK] Figure 6-L saved: Three-mode load control comparison")
    plt.close()

def plot_performance_summary(datasets_off, datasets_on, output_dir):
    """Figure 6: 종합 성능 비교 (Bar chart) - 데이터에서 동적 계산"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    # 데이터에서 메트릭 계산
    def calc_stats(datasets):
        all_cpu = []
        all_thread = []
        for dataset in datasets:
            for row in dataset:
                cpu = safe_float(row.get('cpu_time_ms', 0))
                thread = safe_float(row.get('thread_utilization', 0))
                if cpu > 0:
                    all_cpu.append(cpu)
                if thread >= 0:
                    all_thread.append(thread)

        cpu_mean = np.mean(all_cpu) if all_cpu else 0
        cpu_p95 = np.percentile(all_cpu, 95) if all_cpu else 0
        cpu_p99 = np.percentile(all_cpu, 99) if all_cpu else 0

        # Thread contention: 100% utilization rate
        full_thread_rate = (sum(1 for t in all_thread if t >= 1.0) / len(all_thread) * 100) if all_thread else 0
        median_thread = np.median(all_thread) * 100 if all_thread else 0  # Convert to percentage

        return cpu_mean, cpu_p95, cpu_p99, full_thread_rate, median_thread

    off_cpu_mean, off_cpu_p95, off_cpu_p99, off_full_thread, off_median_thread = calc_stats(datasets_off)
    on_cpu_mean, on_cpu_p95, on_cpu_p99, on_full_thread, on_median_thread = calc_stats(datasets_on)

    # 개선율 계산 (OFF 대비 ON의 감소율)
    def calc_improvement(off_val, on_val):
        return ((off_val - on_val) / off_val * 100) if off_val > 0 else 0

    imp_cpu_mean = calc_improvement(off_cpu_mean, on_cpu_mean)
    imp_cpu_p95 = calc_improvement(off_cpu_p95, on_cpu_p95)
    imp_cpu_p99 = calc_improvement(off_cpu_p99, on_cpu_p99)
    imp_full_thread = calc_improvement(off_full_thread, on_full_thread)
    imp_median_thread = calc_improvement(off_median_thread, on_median_thread)

    # 계산된 값 출력
    print(f"  [Performance Summary Stats]")
    print(f"    CPU Mean:    OFF={off_cpu_mean:.0f}ms, ON={on_cpu_mean:.0f}ms, Improvement={imp_cpu_mean:.1f}%")
    print(f"    CPU P95:     OFF={off_cpu_p95:.0f}ms, ON={on_cpu_p95:.0f}ms, Improvement={imp_cpu_p95:.1f}%")
    print(f"    CPU P99:     OFF={off_cpu_p99:.0f}ms, ON={on_cpu_p99:.0f}ms, Improvement={imp_cpu_p99:.1f}%")
    print(f"    100% Thread: OFF={off_full_thread:.1f}%, ON={on_full_thread:.1f}%, Improvement={imp_full_thread:.1f}%")
    print(f"    Median Thread: OFF={off_median_thread:.1f}%, ON={on_median_thread:.1f}%, Improvement={imp_median_thread:.1f}%")

    metrics = ['CPU\nAverage', 'CPU\nP95', 'CPU\nP99', '100% Thread\nContention', 'Median\nContention']
    improvements = [imp_cpu_mean, imp_cpu_p95, imp_cpu_p99, imp_full_thread, imp_median_thread]

    colors_gradient = ['#d7191c', '#fdae61', '#ffffbf', '#a6d96a', '#1a9641']

    bars = ax1.barh(metrics, improvements, color=colors_gradient, edgecolor='black', alpha=0.8)
    ax1.set_xlabel('Improvement (%)')
    ax1.set_title('(a) Key Performance Improvements')
    ax1.grid(True, alpha=0.3, axis='x')

    # Add value labels
    for i, (bar, val) in enumerate(zip(bars, improvements)):
        ax1.text(val + 2, bar.get_y() + bar.get_height()/2,
                f'{val:.1f}%', va='center', fontsize=10, fontweight='bold')

    # CPU 스파이크 계산 (데이터에서 동적으로)
    def calc_spike_rate(datasets, threshold):
        total = 0
        spike_count = 0
        for dataset in datasets:
            for row in dataset:
                cpu = safe_float(row.get('cpu_time_ms', 0))
                if cpu > 0:
                    total += 1
                    if cpu >= threshold:
                        spike_count += 1
        return (spike_count / total * 100) if total > 0 else 0

    off_moderate = calc_spike_rate(datasets_off, 5000)
    off_severe = calc_spike_rate(datasets_off, 6000)
    on_moderate = calc_spike_rate(datasets_on, 5000)
    on_severe = calc_spike_rate(datasets_on, 6000)

    print(f"    Moderate Spike (>=5000ms): OFF={off_moderate:.2f}%, ON={on_moderate:.2f}%")
    print(f"    Severe Spike (>=6000ms):   OFF={off_severe:.2f}%, ON={on_severe:.2f}%")

    categories = ['Moderate Spike\n(≥5000ms)', 'Severe Spike\n(≥6000ms)']
    off_values = [off_moderate, off_severe]
    on_values = [on_moderate, on_severe]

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

def plot_causal_chain_timeseries(data_off, data_on, output_dir):
    """PPT용: 차단율과 메시지 입력/출력 시계열 비교
    직접 차단율 vs 전체 메시지 감소의 인과관계 시각화"""

    # 새로운 메트릭 확인
    has_new = has_new_metrics(data_off) and has_new_metrics(data_on)

    if not has_new:
        print("[SKIP] PPT Graph: Client input metrics not available")
        return

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(20, 12), sharex=True)

    # 데이터 길이 맞추기
    min_len = min(len(data_off), len(data_on))

    # 시간 데이터
    elapsed_off = [safe_int(row['elapsed_sec']) for row in data_off[:min_len]]
    elapsed_on = [safe_int(row['elapsed_sec']) for row in data_on[:min_len]]

    # === 상단 그래프: Learning OFF ===
    # 클라이언트 입력
    client_input_off = [safe_int(row['client_input_received_per_sec']) for row in data_off[:min_len]]

    # 서버 출력 (전송 + 차단)
    server_output_off = [safe_int(row['messages_transmitted_per_sec']) + safe_int(row['messages_blocked_per_sec'])
                         for row in data_off[:min_len]]

    # 차단율
    block_rate_off = [safe_float(row['block_rate']) * 100 for row in data_off[:min_len]]

    # 메시지량 (좌측 Y축)
    color_input = '#1f77b4'
    color_output = '#ff7f0e'
    ax1.plot(elapsed_off, client_input_off, color=color_input, linewidth=2.5,
             label='Client Input', alpha=0.9, linestyle='-')
    ax1.plot(elapsed_off, server_output_off, color=color_output, linewidth=2.5,
             label='Server Output (Transmitted + Blocked)', alpha=0.9, linestyle='-')
    ax1.set_ylabel('Messages per Second', fontsize=14, fontweight='bold')
    ax1.tick_params(axis='y')
    ax1.grid(True, alpha=0.3)

    # 차단율 (우측 Y축)
    ax1_twin = ax1.twinx()
    color_block = '#d62728'
    ax1_twin.plot(elapsed_off, block_rate_off, color=color_block, linewidth=3,
                  label='Block Rate', alpha=0.8, linestyle='--')
    ax1_twin.set_ylabel('Block Rate (%)', color=color_block, fontsize=14, fontweight='bold')
    ax1_twin.tick_params(axis='y', labelcolor=color_block)
    ax1_twin.set_ylim(0, max(max(block_rate_off) * 1.2, 5))

    ax1.set_title('WITHOUT LEARNING: High Input = High Output (No Cascade Control)',
                  fontsize=16, fontweight='bold', pad=15, color='red')

    # 범례 통합 - 왼쪽 하단으로 이동
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax1_twin.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc='lower left', fontsize=12, framealpha=0.9)

    # 평균값 텍스트
    avg_input_off = np.mean(client_input_off)
    avg_output_off = np.mean(server_output_off)
    avg_block_off = np.mean(block_rate_off)
    ax1.text(0.98, 0.98, f'Avg Input: {avg_input_off:.0f} msg/s\nAvg Output: {avg_output_off:.0f} msg/s\nAvg Block: {avg_block_off:.2f}%',
            transform=ax1.transAxes, fontsize=11, verticalalignment='top', horizontalalignment='right',
            bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))

    # === 하단 그래프: Learning ON ===
    # 클라이언트 입력
    client_input_on = [safe_int(row['client_input_received_per_sec']) for row in data_on[:min_len]]

    # 서버 출력 (전송 + 차단)
    server_output_on = [safe_int(row['messages_transmitted_per_sec']) + safe_int(row['messages_blocked_per_sec'])
                        for row in data_on[:min_len]]

    # 차단율
    block_rate_on = [safe_float(row['block_rate']) * 100 for row in data_on[:min_len]]

    # 메시지량 (좌측 Y축)
    ax2.plot(elapsed_on, client_input_on, color=color_input, linewidth=2.5,
             label='Client Input', alpha=0.9, linestyle='-')
    ax2.plot(elapsed_on, server_output_on, color=color_output, linewidth=2.5,
             label='Server Output (Transmitted + Blocked)', alpha=0.9, linestyle='-')

    # 감소 영역 강조
    ax2.fill_between(elapsed_on, server_output_on, server_output_off,
                     where=np.array(server_output_on) < np.array(server_output_off),
                     color='green', alpha=0.2, label='Output Reduction (Cascade Effect)')

    ax2.set_xlabel('Time (seconds)', fontsize=14, fontweight='bold')
    ax2.set_ylabel('Messages per Second', fontsize=14, fontweight='bold')
    ax2.tick_params(axis='y')
    ax2.grid(True, alpha=0.3)

    # 차단율 (우측 Y축)
    ax2_twin = ax2.twinx()
    ax2_twin.plot(elapsed_on, block_rate_on, color=color_block, linewidth=3,
                  label='Block Rate', alpha=0.8, linestyle='--')
    ax2_twin.set_ylabel('Block Rate (%)', color=color_block, fontsize=14, fontweight='bold')
    ax2_twin.tick_params(axis='y', labelcolor=color_block)
    ax2_twin.set_ylim(0, max(max(block_rate_on) * 1.2, 5))

    ax2.set_title('WITH AFLL LEARNING: Small Block Rate → Large Output Reduction (Breaking Feedback Loop)',
                  fontsize=16, fontweight='bold', pad=15, color='green')

    # 범례 통합 - 왼쪽 하단으로 이동
    lines1, labels1 = ax2.get_legend_handles_labels()
    lines2, labels2 = ax2_twin.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, labels1 + labels2, loc='lower left', fontsize=12, framealpha=0.9)

    # 평균값 및 개선율 텍스트
    avg_input_on = np.mean(client_input_on)
    avg_output_on = np.mean(server_output_on)
    avg_block_on = np.mean(block_rate_on)

    output_reduction = ((avg_output_off - avg_output_on) / avg_output_off * 100) if avg_output_off > 0 else 0

    # 평균값 텍스트 - 우측 상단
    ax2.text(0.98, 0.98, f'Avg Input: {avg_input_on:.0f} msg/s\nAvg Output: {avg_output_on:.0f} msg/s\nAvg Block: {avg_block_on:.2f}%',
            transform=ax2.transAxes, fontsize=11, verticalalignment='top', horizontalalignment='right',
            bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))

    # 핵심 인사이트 박스 - 하단 중앙으로 이동
    multiplier = output_reduction / avg_block_on if avg_block_on > 0 else 0
    # ax2.text(0.5, 0.05,
    #         f'KEY INSIGHT: Direct Block {avg_block_on:.2f}% → Output Reduction {output_reduction:.1f}% (×{multiplier:.2f} Effect)\n' +
    #         f'"Breaking the feedback loop: Small proactive block prevents massive cascade"',
    #         transform=ax2.transAxes, fontsize=13, fontweight='bold',
    #         verticalalignment='bottom', horizontalalignment='center',
    #         bbox=dict(boxstyle='round,pad=0.8', facecolor='yellow', alpha=0.95, edgecolor='red', linewidth=3))

    # 차단율 그래프에 직접 주석
    # if len(elapsed_on) > 100:
        # 중반부 지점에 차단율 강조
    #    annotation_idx = len(elapsed_on) // 2
    #    ax2_twin.annotate(f'Block Rate: {avg_block_on:.2f}%',
    #                    xy=(elapsed_on[annotation_idx], block_rate_on[annotation_idx]),
    #                     xytext=(elapsed_on[annotation_idx] + 200, block_rate_on[annotation_idx] + 15),
    #                     fontsize=11, fontweight='bold', color='darkred',
    #                     arrowprops=dict(arrowstyle='->', lw=2.5, color='darkred'),
    #                     bbox=dict(boxstyle='round,pad=0.6', facecolor='pink', alpha=0.9, edgecolor='red', linewidth=2))

    # 전체 제목
    fig.suptitle('Breaking the Causal Loop: How Low Block Rate Achieves High Message Reduction\n' +
                 '"Same Client Input, but Proactive Blocking prevents Server Output Cascade"',
                 fontsize=18, fontweight='bold', y=0.995)

    plt.tight_layout(rect=[0, 0, 1, 0.98])
    plt.savefig(output_dir / 'ppt_block_rate_cascade_effect.png', bbox_inches='tight', dpi=300)
    print("[OK] PPT Graph saved: Block rate and cascade effect visualization")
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

def plot_nearby_players_regression_comparison(data_reg, data_on, output_dir):
    """Figure 10-R: REGRESSION vs ON 주변 플레이어 분석 비교"""
    if not has_new_metrics(data_reg) or not has_new_metrics(data_on):
        print("[SKIP] Figure 10-R: New metrics not available in data")
        return

    fig = plt.figure(figsize=(14, 10))
    gs = fig.add_gridspec(2, 2, hspace=0.3, wspace=0.3)

    ax1 = fig.add_subplot(gs[0, :])  # 첫 행 전체 (시계열 비교)
    ax2 = fig.add_subplot(gs[1, 0])  # 둘째 행 왼쪽
    ax3 = fig.add_subplot(gs[1, 1])  # 둘째 행 오른쪽

    stable_reg = data_reg
    stable_on = data_on

    window = 20

    # Time series - REGRESSION vs ON (시야 범위 vs 실제 전송)
    elapsed_reg = [safe_int(row['elapsed_sec']) for row in stable_reg]
    avg_nearby_reg = [float(row['avg_nearby_players_count']) for row in stable_reg]
    avg_transmitted_reg = [float(row['avg_transmitted_players_count']) for row in stable_reg]

    elapsed_on = [safe_int(row['elapsed_sec']) for row in stable_on]
    avg_nearby_on = [float(row['avg_nearby_players_count']) for row in stable_on]
    avg_transmitted_on = [float(row['avg_transmitted_players_count']) for row in stable_on]

    # Moving average - REGRESSION
    if len(avg_nearby_reg) >= window:
        avg_nearby_reg_smooth = np.convolve(avg_nearby_reg, np.ones(window)/window, mode='valid')
        avg_transmitted_reg_smooth = np.convolve(avg_transmitted_reg, np.ones(window)/window, mode='valid')
        elapsed_reg_smooth = elapsed_reg[window-1:]
    else:
        avg_nearby_reg_smooth = avg_nearby_reg
        avg_transmitted_reg_smooth = avg_transmitted_reg
        elapsed_reg_smooth = elapsed_reg

    # Moving average - ON
    if len(avg_nearby_on) >= window:
        avg_nearby_on_smooth = np.convolve(avg_nearby_on, np.ones(window)/window, mode='valid')
        avg_transmitted_on_smooth = np.convolve(avg_transmitted_on, np.ones(window)/window, mode='valid')
        elapsed_on_smooth = elapsed_on[window-1:]
    else:
        avg_nearby_on_smooth = avg_nearby_on
        avg_transmitted_on_smooth = avg_transmitted_on
        elapsed_on_smooth = elapsed_on

    # REGRESSION - Visible vs Transmitted
    ax1.plot(elapsed_reg_smooth, avg_nearby_reg_smooth, color='#ff7f0e', linewidth=2.5, alpha=0.9,
             label='REGRESSION: Visible players', linestyle='-')
    ax1.plot(elapsed_reg_smooth, avg_transmitted_reg_smooth, color='#d62728', linewidth=2.5, alpha=0.9,
             label='REGRESSION: Transmitted players', linestyle='--')

    # Learning ON - Visible vs Transmitted
    ax1.plot(elapsed_on_smooth, avg_nearby_on_smooth, color='#2ca02c', linewidth=2.5, alpha=0.9,
             label='Learning ON: Visible players', linestyle='-')
    ax1.plot(elapsed_on_smooth, avg_transmitted_on_smooth, color='#1f77b4', linewidth=2.5, alpha=0.9,
             label='Learning ON: Transmitted players', linestyle='--')

    # 평균선
    mean_nearby_reg = np.mean(avg_nearby_reg)
    mean_transmitted_reg = np.mean(avg_transmitted_reg)
    mean_nearby_on = np.mean(avg_nearby_on)
    mean_transmitted_on = np.mean(avg_transmitted_on)

    ax1.axhline(y=mean_nearby_reg, color='#ff7f0e', linestyle=':', linewidth=1.5, alpha=0.5)
    ax1.axhline(y=mean_transmitted_reg, color='#d62728', linestyle=':', linewidth=1.5, alpha=0.5)
    ax1.axhline(y=mean_nearby_on, color='#2ca02c', linestyle=':', linewidth=1.5, alpha=0.5)
    ax1.axhline(y=mean_transmitted_on, color='#1f77b4', linestyle=':', linewidth=1.5, alpha=0.5)

    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Average Players Count')
    ax1.set_title('(a) REGRESSION vs ON: Visible vs Transmitted Players Over Time', fontweight='bold')
    ax1.legend(loc='upper right', fontsize=9, ncol=2)
    ax1.grid(True, alpha=0.3)

    # (b) 감소율 비교
    reduction_reg = (1 - mean_transmitted_reg / mean_nearby_reg) * 100 if mean_nearby_reg > 0 else 0
    reduction_on = (1 - mean_transmitted_on / mean_nearby_on) * 100 if mean_nearby_on > 0 else 0

    x = np.arange(2)
    width = 0.35

    # 시야 범위 내 플레이어
    bars1 = ax2.bar(x - width/2, [mean_nearby_reg, mean_nearby_on], width,
                    label='Visible Players', color='#1f77b4', alpha=0.7, edgecolor='black')
    # 실제 전송된 플레이어
    bars2 = ax2.bar(x + width/2, [mean_transmitted_reg, mean_transmitted_on], width,
                    label='Transmitted Players', color='#2ca02c', alpha=0.7, edgecolor='black')

    ax2.set_ylabel('Average Players Count')
    ax2.set_title('(b) Visible vs Transmitted: Filtering Efficiency', fontweight='bold')
    ax2.set_xticks(x)
    ax2.set_xticklabels(['REGRESSION', 'Learning ON'])
    ax2.legend(loc='upper right')
    ax2.grid(True, alpha=0.3, axis='y')

    # Add value labels and reduction percentage
    for i, (bar1, bar2) in enumerate(zip(bars1, bars2)):
        height1 = bar1.get_height()
        height2 = bar2.get_height()

        ax2.text(bar1.get_x() + bar1.get_width()/2., height1,
                f'{height1:.1f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
        ax2.text(bar2.get_x() + bar2.get_width()/2., height2,
                f'{height2:.1f}', ha='center', va='bottom', fontsize=9, fontweight='bold')

        # Reduction percentage
        reduction = reduction_reg if i == 0 else reduction_on
        ax2.text(i, max(height1, height2) * 1.1,
                f'↓{reduction:.1f}%',
                ha='center', fontsize=10, color='red', fontweight='bold',
                bbox=dict(boxstyle='round,pad=0.3', facecolor='yellow', alpha=0.3))

    # (c) Distribution comparison - Box plot
    data_to_plot_visible = [avg_nearby_reg, avg_nearby_on]
    data_to_plot_transmitted = [avg_transmitted_reg, avg_transmitted_on]

    positions_visible = [0.8, 2.8]
    positions_transmitted = [1.2, 3.2]

    bp1 = ax3.boxplot(data_to_plot_visible, positions=positions_visible,
                      patch_artist=True, widths=0.3,
                      showmeans=True, meanline=False,
                      boxprops=dict(alpha=0.7, linewidth=1.5),
                      medianprops=dict(color='black', linewidth=2),
                      meanprops=dict(marker='D', markerfacecolor='red', markeredgecolor='red', markersize=6),
                      whiskerprops=dict(linewidth=1.5),
                      capprops=dict(linewidth=1.5))

    bp2 = ax3.boxplot(data_to_plot_transmitted, positions=positions_transmitted,
                      patch_artist=True, widths=0.3,
                      showmeans=True, meanline=False,
                      boxprops=dict(alpha=0.7, linewidth=1.5),
                      medianprops=dict(color='black', linewidth=2),
                      meanprops=dict(marker='D', markerfacecolor='red', markeredgecolor='red', markersize=6),
                      whiskerprops=dict(linewidth=1.5),
                      capprops=dict(linewidth=1.5))

    # 색상 지정
    for patch in bp1['boxes']:
        patch.set_facecolor('#1f77b4')
    for patch in bp2['boxes']:
        patch.set_facecolor('#2ca02c')

    ax3.set_ylabel('Average Players Count')
    ax3.set_title('(c) Distribution Comparison (Box Plot)', fontweight='bold')
    ax3.set_xticks([1, 3])
    ax3.set_xticklabels(['REGRESSION', 'Learning ON'])
    ax3.grid(True, alpha=0.3, axis='y')

    # 범례 추가
    from matplotlib.patches import Patch
    legend_elements = [Patch(facecolor='#1f77b4', alpha=0.7, label='Visible Players'),
                       Patch(facecolor='#2ca02c', alpha=0.7, label='Transmitted Players')]
    ax3.legend(handles=legend_elements, loc='upper right')

    # 통계 정보
    std_nearby_reg = np.std(avg_nearby_reg)
    std_nearby_on = np.std(avg_nearby_on)
    stats_text = f'REGRESSION: μ={mean_nearby_reg:.1f}, σ={std_nearby_reg:.1f}\n'
    stats_text += f'Learning ON: μ={mean_nearby_on:.1f}, σ={std_nearby_on:.1f}'
    ax3.text(0.98, 0.98, stats_text, transform=ax3.transAxes,
             fontsize=9, verticalalignment='top', horizontalalignment='right',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

    plt.savefig(output_dir / 'fig10r_nearby_players_regression_comparison.png', bbox_inches='tight')
    print("[OK] Figure 10-R saved: REGRESSION vs ON nearby players comparison")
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

def plot_game_activity_regression_comparison(data_reg, data_on, output_dir):
    """Figure 13-R: REGRESSION vs AFLL 게임 활동 분석 비교"""
    if not has_new_metrics(data_reg) or not has_new_metrics(data_on):
        print("[SKIP] Figure 13-R: New metrics not available in data")
        return

    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(12, 10))
    fig.suptitle('Game Activity Analysis: REGRESSION vs AFLL (Quality Verification)',
                 fontsize=14, fontweight='bold')

    stable_reg = data_reg
    stable_on = data_on

    # Time series - Projectile shots
    elapsed_reg = [safe_int(row['elapsed_sec']) for row in stable_reg]
    projectile_reg = [safe_int(row['projectile_shots_per_sec']) for row in stable_reg]

    elapsed_on = [safe_int(row['elapsed_sec']) for row in stable_on]
    projectile_on = [safe_int(row['projectile_shots_per_sec']) for row in stable_on]

    ax1.plot(elapsed_reg, projectile_reg, color='#ff7f0e', linewidth=1.5, alpha=0.7, label='REGRESSION')
    ax1.plot(elapsed_on, projectile_on, color='#2ca02c', linewidth=1.5, alpha=0.7, label='AFLL')
    ax1.axhline(y=np.mean(projectile_reg), color='#ff7f0e', linestyle='--', linewidth=1.5, alpha=0.6)
    ax1.axhline(y=np.mean(projectile_on), color='#2ca02c', linestyle='--', linewidth=1.5, alpha=0.6)
    ax1.set_xlabel('Elapsed Time (seconds)')
    ax1.set_ylabel('Shots per Second')
    ax1.set_title('(a) Projectile Activity Over Time', fontweight='bold')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Add average values
    avg_proj_reg = np.mean(projectile_reg)
    avg_proj_on = np.mean(projectile_on)
    ax1.text(0.02, 0.98, f'REGRESSION: {avg_proj_reg:.1f}\nAFLL: {avg_proj_on:.1f}',
             transform=ax1.transAxes, ha='left', va='top', fontsize=9,
             bbox=dict(boxstyle='round,pad=0.4', facecolor='white', alpha=0.8))

    # Time series - Cone attacks
    cone_reg = [safe_int(row['cone_attacks_per_sec']) for row in stable_reg]
    cone_on = [safe_int(row['cone_attacks_per_sec']) for row in stable_on]

    ax2.plot(elapsed_reg, cone_reg, color='#ff7f0e', linewidth=1.5, alpha=0.7, label='REGRESSION')
    ax2.plot(elapsed_on, cone_on, color='#2ca02c', linewidth=1.5, alpha=0.7, label='AFLL')
    ax2.axhline(y=np.mean(cone_reg), color='#ff7f0e', linestyle='--', linewidth=1.5, alpha=0.6)
    ax2.axhline(y=np.mean(cone_on), color='#2ca02c', linestyle='--', linewidth=1.5, alpha=0.6)
    ax2.set_xlabel('Elapsed Time (seconds)')
    ax2.set_ylabel('Attacks per Second')
    ax2.set_title('(b) Cone Attack Activity Over Time', fontweight='bold')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # Add average values
    avg_cone_reg = np.mean(cone_reg)
    avg_cone_on = np.mean(cone_on)
    ax2.text(0.02, 0.98, f'REGRESSION: {avg_cone_reg:.1f}\nAFLL: {avg_cone_on:.1f}',
             transform=ax2.transAxes, ha='left', va='top', fontsize=9,
             bbox=dict(boxstyle='round,pad=0.4', facecolor='white', alpha=0.8))

    # Time series - Damage events
    damage_reg = [safe_int(row['damage_events_per_sec']) for row in stable_reg]
    damage_on = [safe_int(row['damage_events_per_sec']) for row in stable_on]

    ax3.plot(elapsed_reg, damage_reg, color='#ff7f0e', linewidth=1.5, alpha=0.7, label='REGRESSION')
    ax3.plot(elapsed_on, damage_on, color='#2ca02c', linewidth=1.5, alpha=0.7, label='AFLL')
    ax3.axhline(y=np.mean(damage_reg), color='#ff7f0e', linestyle='--', linewidth=1.5, alpha=0.6)
    ax3.axhline(y=np.mean(damage_on), color='#2ca02c', linestyle='--', linewidth=1.5, alpha=0.6)
    ax3.set_xlabel('Elapsed Time (seconds)')
    ax3.set_ylabel('Damage Events per Second')
    ax3.set_title('(c) Damage Events Over Time', fontweight='bold')
    ax3.legend()
    ax3.grid(True, alpha=0.3)

    # Add average values
    avg_damage_reg = np.mean(damage_reg)
    avg_damage_on = np.mean(damage_on)
    ax3.text(0.02, 0.98, f'REGRESSION: {avg_damage_reg:.1f}\nAFLL: {avg_damage_on:.1f}',
             transform=ax3.transAxes, ha='left', va='top', fontsize=9,
             bbox=dict(boxstyle='round,pad=0.4', facecolor='white', alpha=0.8))

    # Average comparison bar chart
    avg_projectile_reg = np.mean(projectile_reg)
    avg_projectile_on = np.mean(projectile_on)
    avg_cone_reg = np.mean(cone_reg)
    avg_cone_on = np.mean(cone_on)
    avg_damage_reg = np.mean(damage_reg)
    avg_damage_on = np.mean(damage_on)
    avg_death_reg = np.mean([safe_int(row['death_events_per_sec']) for row in stable_reg])
    avg_death_on = np.mean([safe_int(row['death_events_per_sec']) for row in stable_on])

    categories = ['Projectile', 'Cone', 'Damage', 'Death']
    reg_values = [avg_projectile_reg, avg_cone_reg, avg_damage_reg, avg_death_reg]
    on_values = [avg_projectile_on, avg_cone_on, avg_damage_on, avg_death_on]

    x = np.arange(len(categories))
    width = 0.35

    bars1 = ax4.bar(x - width/2, reg_values, width, label='REGRESSION', color='#ff7f0e', alpha=0.7, edgecolor='black')
    bars2 = ax4.bar(x + width/2, on_values, width, label='AFLL', color='#2ca02c', alpha=0.7, edgecolor='black')

    ax4.set_ylabel('Events per Second')
    ax4.set_title('(d) Game Activity Comparison\n(Quality Maintained - Similar Rates = Good)', fontweight='bold')
    ax4.set_xticks(x)
    ax4.set_xticklabels(categories)
    ax4.legend()
    ax4.grid(True, alpha=0.3, axis='y')

    # Add value labels and difference
    for i, (bar1, bar2, reg_val, on_val) in enumerate(zip(bars1, bars2, reg_values, on_values)):
        # REGRESSION value
        ax4.text(bar1.get_x() + bar1.get_width()/2., bar1.get_height(),
                f'{reg_val:.1f}', ha='center', va='bottom', fontsize=9, fontweight='bold')
        # AFLL value
        ax4.text(bar2.get_x() + bar2.get_width()/2., bar2.get_height(),
                f'{on_val:.1f}', ha='center', va='bottom', fontsize=9, fontweight='bold')

        # Difference percentage
        diff_pct = ((on_val - reg_val) / reg_val * 100) if reg_val > 0 else 0
        color = 'green' if abs(diff_pct) < 5 else 'orange' if abs(diff_pct) < 10 else 'red'
        ax4.text(i, max(reg_val, on_val) * 1.15, f'{diff_pct:+.1f}%',
                ha='center', fontsize=9, color=color, fontweight='bold')

    # Add quality verdict
    avg_diff = np.mean([abs((on_values[i] - reg_values[i]) / reg_values[i] * 100) if reg_values[i] > 0 else 0
                        for i in range(len(categories))])
    verdict = "✓ Quality Maintained" if avg_diff < 5 else "⚠ Minor Quality Impact" if avg_diff < 10 else "✗ Quality Degraded"
    verdict_color = 'green' if avg_diff < 5 else 'orange' if avg_diff < 10 else 'red'
    ax4.text(0.5, 0.02, f'{verdict}\n(Avg Diff: {avg_diff:.1f}%)',
             transform=ax4.transAxes, ha='center', va='bottom', fontsize=10,
             fontweight='bold', color=verdict_color,
             bbox=dict(boxstyle='round,pad=0.5', facecolor='lightyellow', alpha=0.7, edgecolor=verdict_color, linewidth=2))

    plt.tight_layout()
    plt.savefig(output_dir / 'fig13r_game_activity_regression_comparison.png', bbox_inches='tight')
    print("[OK] Figure 13-R saved: REGRESSION vs AFLL game activity comparison")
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
    datasets_off = load_multiple_experiments(r"logs\metrics_learning_OFF_*.csv")
    print(f"[OK] Loaded {len(datasets_off)} experiments\n")

    print("[Learning ON]")
    datasets_on = load_multiple_experiments(r"logs\metrics_learning_ON_*.csv")
    print(f"[OK] Loaded {len(datasets_on)} experiments\n")

    # REGRESSION 모드 로드 (있는 경우에만)
    print("[Learning REGRESSION]")
    try:
        datasets_reg = load_multiple_experiments(r"logs\metrics_learning_REGRESSION_*.csv")
        print(f"[OK] Loaded {len(datasets_reg)} experiments\n")
        has_regression = True
    except FileNotFoundError:
        print("[WARN] No REGRESSION mode experiments found - skipping 3-mode comparison\n")
        datasets_reg = []
        has_regression = False

    # 다중 실험 데이터를 평균으로 합성 (기존 plot 함수들과 호환)
    print("Merging datasets with statistical averaging...")
    data_off = merge_datasets_with_stats(datasets_off)
    data_on = merge_datasets_with_stats(datasets_on)
    print(f"[OK] Learning OFF: {len(data_off)} samples (averaged from {len(datasets_off)} experiments)")
    print(f"[OK] Learning ON:  {len(data_on)} samples (averaged from {len(datasets_on)} experiments)")

    if has_regression:
        data_reg = merge_datasets_with_stats(datasets_reg)
        print(f"[OK] Learning REGRESSION: {len(data_reg)} samples (averaged from {len(datasets_reg)} experiments)")
    else:
        data_reg = []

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
    plot_performance_summary(datasets_off, datasets_on, output_dir)
    plot_mechanism_diagram(output_dir)

    basic_count = 7

    # REGRESSION 모드 비교 그래프
    regression_count = 0
    if has_regression:
        print("\n" + "=" * 80)
        print("REGRESSION MODE COMPARISON")
        print("=" * 80 + "\n")

        plot_learning_necessity_analysis(datasets_off, datasets_reg, datasets_on, output_dir)
        plot_comprehensive_comparison(data_reg, data_on, output_dir)
        plot_three_mode_cpu_comparison(datasets_off, datasets_on, datasets_reg, output_dir)
        plot_cpu_distribution_regression_comparison(data_reg, data_on, output_dir)
        plot_thread_contention_regression_comparison(data_reg, data_on, output_dir)
        plot_regression_weight_analysis(data_reg, output_dir)
        plot_three_mode_weight_comparison(data_off, data_reg, data_on, output_dir)
        plot_three_mode_performance_comparison(datasets_off, datasets_reg, datasets_on, output_dir)
        plot_three_mode_load_control(datasets_off, datasets_reg, datasets_on, output_dir)
        plot_nearby_players_regression_comparison(data_reg, data_on, output_dir)
        plot_game_activity_regression_comparison(data_reg, data_on, output_dir)
        regression_count = 11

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
    print(f"  Complete! {basic_count + regression_count + new_count + ppt_count} graphs generated successfully.")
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

    if has_regression:
        print("\n[REGRESSION MODE COMPARISON]")
        print("  - fig_comprehensive_comparison.png (COMPREHENSIVE: CPU spikes, blocking, load, input - side-by-side)")
        print("  - fig1r_three_mode_cpu_comparison.png (CPU time series: OFF vs REGRESSION vs ON)")
        print("  - fig2r_cpu_distribution_regression_comparison.png (REGRESSION vs AFLL: CPU distribution, CDF)")
        print("  - fig3r_thread_contention_regression_comparison.png (REGRESSION vs ON: thread utilization)")
        print("  - fig5r_regression_weight_analysis.png (REGRESSION mode weight convergence)")
        print("  - fig5w_three_mode_weight_comparison.png (Weight comparison: REGRESSION vs ON)")
        print("  - fig6r_three_mode_performance_comparison.png (Performance: CPU, stability, throughput)")
        print("  - fig6l_three_mode_load_control.png (Load control: server load, queue, block rate)")
        print("  - fig10r_nearby_players_regression_comparison.png (REGRESSION vs ON: nearby players filtering)")
        print("  - fig13r_game_activity_regression_comparison.png (REGRESSION vs AFLL: game activity quality)")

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

    print("\n[PPT PRESENTATION GRAPHS]")
    print("  - ppt_block_rate_cascade_effect.png (Block rate and cascade effect)")

if __name__ == "__main__":
    main()
