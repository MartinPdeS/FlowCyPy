// The sidebar changes the content width after the initial Plotly render.
const figureObserver = new ResizeObserver(entries => {
    for (const {target, contentRect} of entries) {
        if (contentRect.width > 0) Plotly.relayout(target, {width: contentRect.width});
    }
});
document.querySelectorAll(".plotly-graph-div").forEach(figure => {
    figure.closest(".bd-article")?.style.setProperty("max-width", "100%");
    figureObserver.observe(figure);

    // Reflow paired panels, keeping the axes of marginal histograms linked.
    const {xaxis, xaxis2, xaxis3, yaxis, yaxis2, height, legend} = figure.layout;
    if (!xaxis2 || xaxis3 || xaxis2.domain[0] === xaxis.domain[0]) return;
    const wide = {
        "xaxis.domain": xaxis.domain.slice(), "xaxis2.domain": xaxis2.domain.slice(),
        "yaxis.domain": yaxis.domain.slice(), "yaxis2.domain": yaxis2.domain.slice(),
        "yaxis2.showticklabels": yaxis2.showticklabels ?? true,
        "legend.y": legend?.y ?? -0.2, height,
    };
    const narrow = {
        "xaxis.domain": [0, 1], "xaxis2.domain": [0, 1],
        "yaxis.domain": [0.59, 1], "yaxis2.domain": [0, 0.41],
        "yaxis2.showticklabels": true, "legend.y": -0.12, height: 830,
    };
    const screenWidth = window.matchMedia("(max-width: 720px)");
    const reflow = () => {
        const layout = screenWidth.matches ? narrow : wide;
        figure.style.height = layout.height + "px";
        Plotly.relayout(figure, {...layout, width: figure.clientWidth});
    };
    screenWidth.addEventListener("change", reflow);
    if (screenWidth.matches) reflow();
});
