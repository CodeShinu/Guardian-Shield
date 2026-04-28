"""
Guardian Shield — Módulo ML
Classificador de fraudes usando Random Forest com dataset sintético
"""

import pickle
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import classification_report

import config

logger = logging.getLogger(__name__)


class MLClassifier:
    """
    Classificador de fraudes baseado em Random Forest.
    Treina automaticamente com dataset sintético se não houver modelo salvo.
    """

    def __init__(self):
        self.model: Optional[RandomForestClassifier] = None
        self.scaler: Optional[StandardScaler] = None
        self.feature_names: List[str] = config.ML_FEATURES
        self.model_loaded: bool = False
        self._load_or_train()

    # ----------------------------------------------------------
    # GERENCIAMENTO DO MODELO
    # ----------------------------------------------------------

    def _load_or_train(self) -> None:
        """Carrega modelo existente ou treina um novo."""
        if self._load_model():
            logger.info("Modelo ML carregado do disco")
        else:
            logger.info("Modelo não encontrado. Iniciando treinamento...")
            self.train()

    def _load_model(self) -> bool:
        """
        Tenta carregar modelo, scaler e features do disco.
        Retorna True se bem-sucedido.
        """
        try:
            if (
                config.ML_MODEL_FILE.exists()
                and config.ML_SCALER_FILE.exists()
                and config.ML_FEATURES_FILE.exists()
            ):
                with open(config.ML_MODEL_FILE, "rb") as f:
                    self.model = pickle.load(f)

                with open(config.ML_SCALER_FILE, "rb") as f:
                    self.scaler = pickle.load(f)

                with open(config.ML_FEATURES_FILE, "rb") as f:
                    self.feature_names = pickle.load(f)

                self.model_loaded = True
                return True

        except Exception as e:
            logger.error("Erro ao carregar modelo: %s", e)

        return False

    def _save_model(self) -> None:
        """Salva modelo, scaler e features no disco."""
        try:
            config.MODELS_DIR.mkdir(parents=True, exist_ok=True)

            with open(config.ML_MODEL_FILE, "wb") as f:
                pickle.dump(self.model, f)

            with open(config.ML_SCALER_FILE, "wb") as f:
                pickle.dump(self.scaler, f)

            with open(config.ML_FEATURES_FILE, "wb") as f:
                pickle.dump(self.feature_names, f)

            logger.info("Modelo salvo em: %s", config.ML_MODEL_FILE)

        except Exception as e:
            logger.error("Erro ao salvar modelo: %s", e)

    # ----------------------------------------------------------
    # GERAÇÃO DE DATASET SINTÉTICO
    # ----------------------------------------------------------

    def generate_synthetic_dataset(
        self, n_samples: Optional[int] = None
    ) -> pd.DataFrame:
        """
        Gera dataset sintético para treinamento (~2000 amostras).
        """
        n = n_samples or config.ML_DATASET_SIZE
        rng = np.random.RandomState(config.ML_RANDOM_STATE)

        # ---- Anúncios LEGÍTIMOS (60%) ----
        n_legit = int(n * 0.6)
        legit = pd.DataFrame({
            "price_deviation": rng.normal(
                0.05, 0.15, n_legit
            ).clip(-0.3, 0.5),
            "account_age_days": rng.randint(
                90, 2000, n_legit
            ).astype(float),
            "duplicate_count": rng.choice(
                [0, 1], n_legit, p=[0.85, 0.15]
            ).astype(float),
            "response_time_hours": rng.exponential(
                4, n_legit
            ).clip(0.5, 48),
            "has_phone": rng.choice(
                [0, 1], n_legit, p=[0.7, 0.3]
            ).astype(float),
            "image_count": rng.randint(3, 15, n_legit).astype(float),
            "description_length": rng.randint(
                100, 800, n_legit
            ).astype(float),
            "nlp_score_norm": rng.beta(1, 5, n_legit),
            "off_platform": rng.choice(
                [0, 1], n_legit, p=[0.95, 0.05]
            ).astype(float),
            "urgency_flag": rng.choice(
                [0, 1], n_legit, p=[0.9, 0.1]
            ).astype(float),
            "label": 0,
        })

        # ---- Anúncios FRAUDULENTOS (40%) ----
        n_fraud = n - n_legit
        fraud = pd.DataFrame({
            "price_deviation": rng.normal(
                -0.45, 0.2, n_fraud
            ).clip(-0.9, 0.1),
            "account_age_days": rng.randint(
                1, 60, n_fraud
            ).astype(float),
            "duplicate_count": rng.randint(2, 20, n_fraud).astype(float),
            "response_time_hours": rng.exponential(
                0.5, n_fraud
            ).clip(0.1, 2),
            "has_phone": rng.choice(
                [0, 1], n_fraud, p=[0.2, 0.8]
            ).astype(float),
            "image_count": rng.randint(1, 4, n_fraud).astype(float),
            "description_length": rng.randint(
                20, 200, n_fraud
            ).astype(float),
            "nlp_score_norm": rng.beta(5, 1, n_fraud),
            "off_platform": rng.choice(
                [0, 1], n_fraud, p=[0.2, 0.8]
            ).astype(float),
            "urgency_flag": rng.choice(
                [0, 1], n_fraud, p=[0.3, 0.7]
            ).astype(float),
            "label": 1,
        })

        dataset = pd.concat([legit, fraud], ignore_index=True)
        dataset = dataset.sample(
            frac=1, random_state=config.ML_RANDOM_STATE
        ).reset_index(drop=True)

        logger.info(
            "Dataset sintético gerado: %d amostras "
            "(%d legítimas, %d fraudes)",
            len(dataset), n_legit, n_fraud,
        )

        return dataset

    # ----------------------------------------------------------
    # TREINAMENTO
    # ----------------------------------------------------------

    def train(
        self, dataset: Optional[pd.DataFrame] = None
    ) -> Dict[str, Any]:
        """
        Treina o modelo Random Forest.

        Args:
            dataset: DataFrame opcional. Se None, gera dataset sintético.

        Returns:
            Dict com métricas de treinamento
        """
        logger.info("Iniciando treinamento do modelo ML...")

        if dataset is None:
            dataset = self.generate_synthetic_dataset()

        X = dataset[self.feature_names].values
        y = dataset["label"].values

        X_train, X_test, y_train, y_test = train_test_split(
            X, y,
            test_size=config.ML_TEST_SIZE,
            random_state=config.ML_RANDOM_STATE,
            stratify=y,
        )

        self.scaler = StandardScaler()
        X_train_scaled = self.scaler.fit_transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)

        self.model = RandomForestClassifier(
            n_estimators=config.ML_N_ESTIMATORS,
            random_state=config.ML_RANDOM_STATE,
            max_depth=10,
            min_samples_split=5,
            min_samples_leaf=2,
            class_weight="balanced",
            n_jobs=-1,
        )
        self.model.fit(X_train_scaled, y_train)

        y_pred = self.model.predict(X_test_scaled)

        cv_scores = cross_val_score(
            self.model, X_train_scaled, y_train,
            cv=5, scoring="f1",
        )

        feature_importances = dict(zip(
            self.feature_names,
            [round(float(v), 4) for v in self.model.feature_importances_],
        ))
        feature_importances = dict(
            sorted(
                feature_importances.items(),
                key=lambda x: x[1],
                reverse=True,
            )
        )

        report = classification_report(y_test, y_pred, output_dict=True)

        metrics: Dict[str, Any] = {
            "accuracy": round(float(report["accuracy"]), 4),
            "precision_fraud": round(
                float(report["1"]["precision"]), 4
            ),
            "recall_fraud": round(float(report["1"]["recall"]), 4),
            "f1_fraud": round(float(report["1"]["f1-score"]), 4),
            "cv_f1_mean": round(float(cv_scores.mean()), 4),
            "cv_f1_std": round(float(cv_scores.std()), 4),
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "feature_importances": feature_importances,
        }

        logger.info(
            "Treinamento concluído | Acurácia: %.4f | "
            "F1-Fraude: %.4f | CV-F1: %.4f±%.4f",
            metrics["accuracy"],
            metrics["f1_fraud"],
            metrics["cv_f1_mean"],
            metrics["cv_f1_std"],
        )

        self._save_model()
        self.model_loaded = True

        return metrics

    # ----------------------------------------------------------
    # PREPARAÇÃO DE FEATURES
    # ----------------------------------------------------------

    def prepare_features(self, raw_data: Dict[str, Any]) -> np.ndarray:
        """
        Converte dados brutos do anúncio em vetor de features.
        """
        price = float(raw_data.get("price", 0) or 0)
        avg_market_price = float(
            raw_data.get("avg_market_price", price) or price
        )

        if avg_market_price > 0:
            price_deviation = (price - avg_market_price) / avg_market_price
        else:
            price_deviation = 0.0

        account_age = float(
            raw_data.get("account_age_days", 365) or 365
        )
        duplicate_count = float(
            raw_data.get("duplicate_count", 0) or 0
        )
        response_time = float(
            raw_data.get("response_time_hours", 24) or 24
        )
        has_phone = float(bool(raw_data.get("has_phone", False)))
        image_count = float(raw_data.get("image_count", 1) or 1)
        description = str(raw_data.get("description", "") or "")
        description_length = float(len(description))

        nlp_score = float(raw_data.get("nlp_score", 0) or 0)
        nlp_score_norm = nlp_score / config.NLP_MAX_SCORE

        off_platform = float(
            bool(raw_data.get("off_platform_payment", False))
        )
        urgency_flag = float(
            bool(raw_data.get("urgency_detected", False))
        )

        features = np.array([[
            price_deviation,
            account_age,
            duplicate_count,
            response_time,
            has_phone,
            image_count,
            description_length,
            nlp_score_norm,
            off_platform,
            urgency_flag,
        ]])

        return features

    # ----------------------------------------------------------
    # PREDIÇÃO
    # ----------------------------------------------------------

    def predict(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Realiza predição de fraude para um anúncio.
        """
        if not self.model_loaded or self.model is None:
            logger.error("Modelo não carregado.")
            return self._error_result("Modelo ML não disponível")

        if self.scaler is None:
            return self._error_result("Scaler não disponível")

        try:
            features = self.prepare_features(raw_data)
            features_scaled = self.scaler.transform(features)

            fraud_probability = float(
                self.model.predict_proba(features_scaled)[0][1]
            )
            prediction = int(self.model.predict(features_scaled)[0])

            ml_score = int(fraud_probability * config.ML_MAX_SCORE)

            feature_importances = dict(zip(
                self.feature_names,
                [
                    round(float(v), 4)
                    for v in self.model.feature_importances_
                ],
            ))

            feature_values = dict(zip(
                self.feature_names,
                features[0].tolist(),
            ))

            top_risk_features: List[Dict[str, Any]] = sorted(
                [
                    {
                        "feature": k,
                        "importance": feature_importances[k],
                        "value": round(feature_values[k], 4),
                    }
                    for k in self.feature_names
                ],
                key=lambda x: x["importance"],
                reverse=True,
            )[:3]

            result: Dict[str, Any] = {
                "fraud_probability": round(fraud_probability, 4),
                "prediction": prediction,
                "prediction_label": (
                    "FRAUDE" if prediction == 1 else "LEGÍTIMO"
                ),
                "ml_score": ml_score,
                "ml_score_max": config.ML_MAX_SCORE,
                "feature_importances": feature_importances,
                "feature_values": feature_values,
                "top_risk_features": top_risk_features,
                "model_loaded": True,
                "error": None,
            }

            logger.info(
                "Predição ML | Prob: %.4f | Score: %d/%d | Label: %s",
                fraud_probability,
                ml_score,
                config.ML_MAX_SCORE,
                result["prediction_label"],
            )

            return result

        except Exception as e:
            logger.error("Erro na predição ML: %s", e)
            return self._error_result(str(e))

    def get_model_info(self) -> Dict[str, Any]:
        """Retorna informações sobre o modelo atual."""
        if not self.model_loaded or self.model is None:
            return {"loaded": False, "error": "Modelo não carregado"}

        return {
            "loaded": True,
            "model_type": type(self.model).__name__,
            "n_estimators": self.model.n_estimators,
            "n_features": len(self.feature_names),
            "feature_names": self.feature_names,
            "model_file": str(config.ML_MODEL_FILE),
            "feature_importances": dict(zip(
                self.feature_names,
                [
                    round(float(v), 4)
                    for v in self.model.feature_importances_
                ],
            )),
        }

    def _error_result(self, error_msg: str) -> Dict[str, Any]:
        """Retorna resultado de erro padronizado."""
        return {
            "fraud_probability": 0.0,
            "prediction": 0,
            "prediction_label": "ERRO",
            "ml_score": 0,
            "ml_score_max": config.ML_MAX_SCORE,
            "feature_importances": {},
            "feature_values": {},
            "top_risk_features": [],
            "model_loaded": False,
            "error": error_msg,
        }