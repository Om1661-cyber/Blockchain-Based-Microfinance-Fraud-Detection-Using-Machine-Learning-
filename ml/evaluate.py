import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from typing import Dict, Any, List
import matplotlib
matplotlib.use("Agg")  # Non-interactive backend
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    roc_curve,
    confusion_matrix,
    classification_report,
)

from ml.config import (
    CONFUSION_MATRIX_FILE,
    ROC_CURVE_FILE,
    FEATURE_IMPORTANCE_FILE,
    RESULTS_DIR,
)



def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_prob: np.ndarray) -> Dict[str, Any]:
    """
    Computes all standard classification metrics.
    """
    acc = accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    auc = roc_auc_score(y_true, y_prob)
    cm = confusion_matrix(y_true, y_pred)
    tn, fp, fn, tp = cm.ravel()
    report = classification_report(y_true, y_pred, target_names=["Normal", "Fraud"], output_dict=True)

    return {
        "accuracy": round(float(acc), 4),
        "precision": round(float(prec), 4),
        "recall": round(float(rec), 4),
        "f1_score": round(float(f1), 4),
        "roc_auc": round(float(auc), 4),
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
        "raw_cm": cm,
        "classification_report": report,
    }


def plot_confusion_matrices(
    cm_dict: Dict[str, np.ndarray],
    filepath: str = CONFUSION_MATRIX_FILE,
) -> None:
    """
    Plots side-by-side confusion matrices for evaluated models.
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    num_models = len(cm_dict)
    fig, axes = plt.subplots(1, num_models, figsize=(6 * num_models, 5))
    if num_models == 1:
        axes = [axes]

    for ax, (name, cm) in zip(axes, cm_dict.items()):
        im = ax.imshow(cm, interpolation="nearest", cmap="Blues")
        ax.set_title(f"Confusion Matrix: {name}", fontsize=12, fontweight="bold", pad=10)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)

        tick_marks = np.arange(2)
        ax.set_xticks(tick_marks)
        ax.set_yticks(tick_marks)
        ax.set_xticklabels(["Normal (0)", "Fraud (1)"], fontsize=10)
        ax.set_yticklabels(["Normal (0)", "Fraud (1)"], fontsize=10)
        ax.set_ylabel("True Label", fontsize=11)
        ax.set_xlabel("Predicted Label", fontsize=11)

        # Annotate cell counts
        thresh = cm.max() / 2.0
        for i in range(cm.shape[0]):
            for j in range(cm.shape[1]):
                ax.text(
                    j,
                    i,
                    f"{cm[i, j]:,}",
                    ha="center",
                    va="center",
                    color="white" if cm[i, j] > thresh else "black",
                    fontsize=12,
                    fontweight="bold",
                )

    plt.tight_layout()
    plt.savefig(filepath, dpi=300)
    plt.close()
    print(f"Confusion matrix visualization saved to: {filepath}")


def plot_roc_curves(
    roc_dict: Dict[str, Dict[str, np.ndarray]],
    filepath: str = ROC_CURVE_FILE,
) -> None:
    """
    Plots overlaid ROC curves for evaluated models.
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    plt.figure(figsize=(8, 6))

    for name, data in roc_dict.items():
        fpr, tpr, _ = roc_curve(data["y_true"], data["y_prob"])
        auc = data["roc_auc"]
        plt.plot(fpr, tpr, lw=2, label=f"{name} (AUC = {auc:.4f})")

    # Baseline diagonal
    plt.plot([0, 1], [0, 1], color="gray", lw=1.5, linestyle="--", label="Random Chance (AUC = 0.5000)")

    plt.xlim([0.0, 1.0])
    plt.ylim([0.0, 1.05])
    plt.xlabel("False Positive Rate (1 - Specificity)", fontsize=11)
    plt.ylabel("True Positive Rate (Recall / Sensitivity)", fontsize=11)
    plt.title("Receiver Operating Characteristic (ROC) Comparison", fontsize=13, fontweight="bold", pad=12)
    plt.legend(loc="lower right", fontsize=10)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.tight_layout()
    plt.savefig(filepath, dpi=300)
    plt.close()
    print(f"ROC curves visualization saved to: {filepath}")


def plot_feature_importances(
    feature_names: List[str],
    importances: np.ndarray,
    top_n: int = 15,
    filepath: str = FEATURE_IMPORTANCE_FILE,
) -> None:
    """
    Plots horizontal bar chart of top Random Forest feature importances.
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    indices = np.argsort(importances)[::-1][:top_n]
    top_names = [feature_names[i] for i in indices]
    top_scores = importances[indices]

    plt.figure(figsize=(10, 6))
    y_pos = np.arange(len(top_names))
    plt.barh(y_pos, top_scores, align="center", color="#2b5c8f", alpha=0.85)
    plt.yticks(y_pos, top_names, fontsize=10)
    plt.gca().invert_yaxis()  # Highest importance at the top
    plt.xlabel("Mean Impurity Reduction (Gini Feature Importance)", fontsize=11)
    plt.title(f"Top {top_n} Most Influential Features (Random Forest)", fontsize=13, fontweight="bold", pad=12)
    plt.grid(axis="x", linestyle=":", alpha=0.6)
    plt.tight_layout()
    plt.savefig(filepath, dpi=300)
    plt.close()
    print(f"Feature importance visualization saved to: {filepath}")
