# indicators.py
import pandas as pd


def sma(close, window):
    return close.rolling(window, min_periods=window).mean()


def signal(close, fast=20, slow=100):
    return (sma(close, fast) > sma(close, slow)).shift(1, fill_value=False)
