"""Bytes de uma planilha -> DataFrame."""

import io

import pandas as pd


def parse(content: bytes, extension: str, options: dict | None = None) -> pd.DataFrame:
    buffer = io.BytesIO(content)
    if extension == ".csv":
        return pd.read_csv(buffer)
    if extension == ".xlsx":
        return pd.read_excel(buffer)
    raise ValueError(f"Formato não suportado para perfilamento: {extension}")
