import plotly.graph_objects as go
import pandas as pd
from FlowCyPy.plotting import distribution


class ClassifierDataFrame(pd.DataFrame):
    """
    A subclass of pandas DataFrame for classifying peaks.
    """

    @property
    def _constructor(self) -> type:
        """Ensure operations return instances of ScattererDataFrame."""
        return self.__class__

    def plot(self, x: tuple[str, str], y: tuple[str, str], **options) -> go.Figure:
        """
        Visualize the classification of peaks using a scatter plot.

        Parameters
        ----------
        x : tuple[str, str]
            Tuple ``(detector_name, feature_name)`` used for the x axis.
        y : tuple[str, str]
            Tuple ``(detector_name, feature_name)`` used for the y axis.

        Raises
        ------
        ValueError
            If the 'Label' column is missing.

        Returns
        -------
        go.Figure
            Joint scatter plot colored by the assigned class label.
        """
        x_detector, x_feature = x
        y_detector, y_feature = y
        if "Label" not in self.columns:
            raise ValueError("Missing 'Label' column. Run `classify_dataset` before plotting.")

        temp = pd.DataFrame(self).unstack(level="Detector" if "Detector" in self.index.names else 2)

        x = temp[(x_feature, x_detector)]
        y = temp[(y_feature, y_detector)]
        label = temp[("Label", y_detector)]

        options.setdefault("xlabel", f"{x_detector} | {x_feature}")
        options.setdefault("ylabel", f"{y_detector} | {y_feature}")
        options.setdefault("title", "Event classification")
        return distribution(
            data=pd.DataFrame({"x": x, "y": y}), axes=["x", "y"], labels=label, **options
        )
