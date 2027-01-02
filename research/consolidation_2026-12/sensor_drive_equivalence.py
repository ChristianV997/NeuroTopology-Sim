"""Exact linear transfer identities for a synthetic FDT ambiguity.

Model A: the physical coordinate x receives a hidden force b*z.
Model B: an equilibrium coordinate x0 is observed through y=x0+e,
where e is a sensor process driven by the same z and filtered at rate a.
Given matched initial x=x0+e, the two observed processes are identical
pathwise, including responses to the same applied input. Physical heat
accounting differs. The toy does not identify physical heat from EEG.
"""
import math

# Diagnostic, not arbitrary precision: reject extreme scales instead of
# silently overflowing intermediate powers or underflowing rates.
MIN_SCALE, MAX_SCALE = 1e-12, 1e12


def _supported(v):
    return type(v) in (int, float) and math.isfinite(v) and (v == 0 or MIN_SCALE <= abs(v) <= MAX_SCALE)


def _check(a, c, b, variance, diffusion, mu):
    vals = (a, c, b, variance, diffusion, mu)
    if not all(_supported(v) for v in vals):
        raise ValueError("parameters outside supported finite scale")
    if min(a, c) <= 0 or min(variance, diffusion) < 0:
        raise ValueError("positive rates and nonnegative noise strengths required")


def spectra(omega, a, c, b, variance, diffusion, mu):
    """Two-sided spectra; cross-spectrum assumes shared x0, independent e1/e2.

    Shared contamination instead preserves its cross-spectrum contribution.
    Independence is an experimental assumption, not implied by two sensors.
    """
    _check(a, c, b, variance, diffusion, mu)
    if not _supported(omega):
        raise ValueError("angular frequency outside supported finite scale")
    response = mu / complex(a, -omega)
    thermal = 2*diffusion/(a*a+omega*omega)
    excess = 2*b*b*c*variance/((c*c+omega*omega)*(a*a+omega*omega))
    return {"response": response, "physical_drive_spectrum": thermal+excess,
            "sensor_contaminated_spectrum": thermal+excess,
        "independent_sensor_cross_spectrum": thermal,
            "excess_spectrum": excess}


def bath_heat_rate(gamma, b, variance, a, c):
    """Mean heat to x bath for model A only, under calibrated Langevin assumptions.

    Requires a physical friction gamma and actual force gamma*b*z; excludes
    energy spent producing z. Model B's x0 has zero mean unforced bath heat.
    """
    _check(a, c, b, variance, 0, 0)
    if not _supported(gamma) or gamma <= 0:
        raise ValueError("positive finite physical friction required")
    return gamma*b*b*variance*c/(a+c)


def demo():
    params = dict(a=1., c=2., b=1., variance=1., diffusion=1., mu=1.)
    return {"scope": "synthetic_identical_observation_laws",
            "frequencies": [{"omega": w, "response_real": x["response"].real,
                             "response_imag": x["response"].imag,
                             "observed_psd": x["physical_drive_spectrum"],
                             "excess_psd": x["excess_spectrum"]}
                            for w in (0., 1., 5.) for x in [spectra(w, **params)]],
            "model_A_calibrated_heat_rate": bath_heat_rate(1., 1., 1., 1., 2.),
            "model_B_coordinate_heat_rate": 0.}


if __name__ == "__main__":
    import json
    print(json.dumps(demo(), indent=2))
