"""Citations for the libraries in use and a methods paragraph built from what runs actually did."""

from __future__ import annotations

import platform
from importlib.metadata import PackageNotFoundError, version
from typing import Any

APP_VERSION = "0.1.0"

# key -> (display name, in-text citation, APA reference, BibTeX)
LIBRARIES: dict[str, dict[str, str]] = {
    "scipy": {
        "name": "SciPy", "cite": "Virtanen et al., 2020",
        "apa": "Virtanen, P., Gommers, R., Oliphant, T. E., Haberland, M., Reddy, T., Cournapeau, D., … SciPy 1.0 Contributors. (2020). SciPy 1.0: Fundamental algorithms for scientific computing in Python. Nature Methods, 17, 261–272. https://doi.org/10.1038/s41592-019-0686-2",
        "bibtex": "@article{virtanen2020scipy,\n  title={SciPy 1.0: Fundamental algorithms for scientific computing in Python},\n  author={Virtanen, Pauli and Gommers, Ralf and Oliphant, Travis E. and others},\n  journal={Nature Methods},\n  volume={17},\n  pages={261--272},\n  year={2020},\n  doi={10.1038/s41592-019-0686-2}\n}",
    },
    "numpy": {
        "name": "NumPy", "cite": "Harris et al., 2020",
        "apa": "Harris, C. R., Millman, K. J., van der Walt, S. J., Gommers, R., Virtanen, P., Cournapeau, D., … Oliphant, T. E. (2020). Array programming with NumPy. Nature, 585, 357–362. https://doi.org/10.1038/s41586-020-2649-2",
        "bibtex": "@article{harris2020numpy,\n  title={Array programming with NumPy},\n  author={Harris, Charles R. and Millman, K. Jarrod and van der Walt, St\\'efan J. and others},\n  journal={Nature},\n  volume={585},\n  pages={357--362},\n  year={2020},\n  doi={10.1038/s41586-020-2649-2}\n}",
    },
    "pandas": {
        "name": "pandas", "cite": "McKinney, 2010",
        "apa": "McKinney, W. (2010). Data structures for statistical computing in Python. In Proceedings of the 9th Python in Science Conference (pp. 56–61). https://doi.org/10.25080/Majora-92bf1922-00a",
        "bibtex": "@inproceedings{mckinney2010pandas,\n  title={Data structures for statistical computing in Python},\n  author={McKinney, Wes},\n  booktitle={Proceedings of the 9th Python in Science Conference},\n  pages={56--61},\n  year={2010},\n  doi={10.25080/Majora-92bf1922-00a}\n}",
    },
    "statsmodels": {
        "name": "statsmodels", "cite": "Seabold & Perktold, 2010",
        "apa": "Seabold, S., & Perktold, J. (2010). statsmodels: Econometric and statistical modeling with Python. In Proceedings of the 9th Python in Science Conference (pp. 92–96). https://doi.org/10.25080/Majora-92bf1922-011",
        "bibtex": "@inproceedings{seabold2010statsmodels,\n  title={statsmodels: Econometric and statistical modeling with Python},\n  author={Seabold, Skipper and Perktold, Josef},\n  booktitle={Proceedings of the 9th Python in Science Conference},\n  pages={92--96},\n  year={2010},\n  doi={10.25080/Majora-92bf1922-011}\n}",
    },
    "scikit-learn": {
        "name": "scikit-learn", "cite": "Pedregosa et al., 2011",
        "apa": "Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., … Duchesnay, É. (2011). Scikit-learn: Machine learning in Python. Journal of Machine Learning Research, 12, 2825–2830.",
        "bibtex": "@article{pedregosa2011scikit,\n  title={Scikit-learn: Machine learning in Python},\n  author={Pedregosa, Fabian and Varoquaux, Ga{\\\"e}l and Gramfort, Alexandre and others},\n  journal={Journal of Machine Learning Research},\n  volume={12},\n  pages={2825--2830},\n  year={2011}\n}",
    },
    "pingouin": {
        "name": "Pingouin", "cite": "Vallat, 2018",
        "apa": "Vallat, R. (2018). Pingouin: Statistics in Python. Journal of Open Source Software, 3(31), 1026. https://doi.org/10.21105/joss.01026",
        "bibtex": "@article{vallat2018pingouin,\n  title={Pingouin: statistics in Python},\n  author={Vallat, Raphael},\n  journal={Journal of Open Source Software},\n  volume={3},\n  number={31},\n  pages={1026},\n  year={2018},\n  doi={10.21105/joss.01026}\n}",
    },
    "scikit-posthocs": {
        "name": "scikit-posthocs", "cite": "Terpilowski, 2019",
        "apa": "Terpilowski, M. (2019). scikit-posthocs: Pairwise multiple comparison tests in Python. Journal of Open Source Software, 4(36), 1169. https://doi.org/10.21105/joss.01169",
        "bibtex": "@article{terpilowski2019scikit,\n  title={scikit-posthocs: Pairwise multiple comparison tests in Python},\n  author={Terpilowski, Maksim A.},\n  journal={Journal of Open Source Software},\n  volume={4},\n  number={36},\n  pages={1169},\n  year={2019},\n  doi={10.21105/joss.01169}\n}",
    },
    "pyDOE3": {
        "name": "pyDOE3", "cite": "Baudin & contributors",
        "apa": "Baudin, M., Christopoulou, M., Collette, Y., & Martinez, J.-M. (n.d.). pyDOE3: Design of experiments for Python [Computer software]. https://github.com/relf/pyDOE3",
        "bibtex": "@misc{pydoe3,\n  title={pyDOE3: Design of experiments for Python},\n  author={Baudin, Maxime and Christopoulou, Maria and Collette, Yann and Martinez, Jean-Marc},\n  howpublished={\\url{https://github.com/relf/pyDOE3}}\n}",
    },
    "python": {
        "name": "Python", "cite": "Python Software Foundation",
        "apa": "Python Software Foundation. (n.d.). Python language reference [Computer software]. https://www.python.org/",
        "bibtex": "@misc{python,\n  title={Python Language Reference},\n  author={{Python Software Foundation}},\n  howpublished={\\url{https://www.python.org/}}\n}",
    },
}

# which libraries each analysis type draws on (beyond numpy/scipy/pandas, which all use)
USES = {
    "outliers": ["scikit-learn"],
    "compare": ["statsmodels", "pingouin", "scikit-posthocs"],
    "regression": ["statsmodels"],
    "correlation": [],
    "pca": ["scikit-learn"],
    "pls": ["scikit-learn"],
    "cluster": ["scikit-learn"],
    "doe": ["statsmodels", "pyDOE3"],
}
ALWAYS = ["python", "numpy", "scipy", "pandas"]

LABEL = {
    "outliers": "outlier detection", "compare": "group comparison", "regression": "regression modelling", "correlation": "correlation analysis",
    "pca": "principal component analysis", "pls": "partial least squares modelling", "cluster": "cluster analysis", "doe": "design-of-experiments analysis",
}


def _ver(pkg: str) -> str | None:
    if pkg == "python":
        return platform.python_version()
    try:
        return version(pkg)
    except PackageNotFoundError:
        return None


def citations(keys: list[str] | None = None) -> dict:
    keys = keys or list(LIBRARIES)
    out = []
    for k in keys:
        if k in LIBRARIES:
            out.append({"key": k, **LIBRARIES[k], "version": _ver(k)})
    return {"app_version": APP_VERSION, "libraries": out}


def _sentence(text: str) -> str:
    text = " ".join(str(text).split()).rstrip(" .")
    return (text[0].upper() + text[1:] + ".") if text else ""


def methods_paragraph(runs: list[dict[str, Any]], alpha: float = 0.05) -> dict:
    """Build the methods text from runs of the form {"type": "compare", "results": {...}}.

    Each analysis states its own decisions in `results["trail"]` (check / result / consequence), so
    the paragraph reports what was done rather than a generic description.
    """
    types = [r.get("type") for r in runs if r.get("type") in USES]
    used = list(ALWAYS)
    for t in types:
        for lib in USES[t]:
            if lib not in used:
                used.append(lib)

    def cite(k: str) -> str:
        v = _ver(k)
        return f"{LIBRARIES[k]['name']} {v} ({LIBRARIES[k]['cite']})" if v else f"{LIBRARIES[k]['name']} ({LIBRARIES[k]['cite']})"

    lead = (f"Statistical analyses were performed in StatTool (v{APP_VERSION}) using Python {_ver('python')} with "
            + ", ".join(cite(k) for k in used if k != "python") + ".")
    parts = [lead]
    for r in runs:
        t = r.get("type")
        res = r.get("results") or {}
        if t not in USES:
            continue
        trail = res.get("trail") or []
        bits = [_sentence(s["consequence"]) for s in trail[:5] if s.get("consequence")]
        info = res.get("data_info") or {}
        n = info.get("n_used")
        head = f"For {LABEL[t]}" + (f" (n = {n})" if n else "") + ", "
        if bits:
            first = bits[0]
            parts.append(head + first[0].lower() + first[1:] + (" " + " ".join(bits[1:]) if len(bits) > 1 else ""))
    parts.append(f"Significance was set at α = {alpha:g}.")
    return {"paragraph": " ".join(p for p in parts if p), "libraries": used}
