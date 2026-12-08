import { TestBed } from "@angular/core/testing";
import { describe, expect, it } from "vitest";
import { PredictionsPanel } from "./predictions";
import { EvaluationPanel } from "./evaluation";
import { validate } from "./data/validation";
import fixture from "../../../docs/viewer/demo.json";
import { temperature } from "./format";

describe("prediction presentation", () => {
  it("keeps zero values and breaks the observed path across a missing day", () => {
    const data = structuredClone(
      validate("Predictions", fixture.predictions[0]),
    );
    data.points[0].observedC = 0;
    data.points[0].predictions[1].predictedC = 0;
    data.points[1].observedC = null;
    const component = TestBed.createComponent(PredictionsPanel);
    component.componentRef.setInput("data", data);
    component.detectChanges();
    const panel = component.componentInstance;
    expect(panel.value(data.points[0], "M1")).toBe(0);
    expect(panel.error(data.points[0], "M1")).toBe(0);
    expect(panel.error(data.points[1], "M1")).toBeNull();
    expect(panel.path("observed").match(/M/g)).toHaveLength(2);
    expect(panel.path("observed")).toContain(`M${panel.x(0)},${panel.y(0)}`);
    expect(temperature(0)).toBe("0,00 °C");
    expect(temperature(null)).toBe("No disponible");
  });

  it("filters inclusively and handles invalid or single-day periods without invalid geometry", () => {
    const component = TestBed.createComponent(PredictionsPanel);
    component.componentRef.setInput(
      "data",
      validate("Predictions", fixture.predictions[0]),
    );
    const panel = component.componentInstance;
    panel.from.set("2025-01-03");
    panel.to.set("2025-01-03");
    expect(panel.points()).toHaveLength(1);
    expect(panel.path("M1")).not.toMatch(/NaN|Infinity/);
    panel.to.set("2025-01-02");
    expect(panel.invalidPeriod()).toBe(true);
    expect(panel.points()).toEqual([]);
  });

  it("model filtering keeps observation context and reports only visible model availability", () => {
    const data = validate(
      "Predictions",
      fixture.predictions.find((p) => p.context.variable === "tmax"),
    );
    const component = TestBed.createComponent(PredictionsPanel);
    component.componentRef.setInput("data", data);
    const panel = component.componentInstance;
    expect(panel.status(data.points[0])).toBe("Predicción no disponible");
    panel.model.set("M1");
    expect(panel.visibleModels()).toEqual(["M1"]);
    expect(panel.status(data.points[0])).toBe("Completo");
    expect(panel.path("observed")).not.toBe("");
  });
});

describe("evaluation comparability", () => {
  it("does not imply a common basis from equal-looking model errors with different denominators", () => {
    const data = structuredClone(
      validate("Evaluation", fixture.evaluations[0]),
    );
    data.models[0].n = 8;
    const component = TestBed.createComponent(EvaluationPanel);
    component.componentRef.setInput("data", data);
    expect(component.componentInstance.barsComparable()).toBe(false);
    expect(component.componentInstance.rainComparison()?.available).toBe(true);
  });

  it("retains the independent M2/M1 zero comparison when M0 is unavailable", () => {
    const data = structuredClone(
      validate("Evaluation", fixture.evaluations[0]),
    );
    data.models[0] = {
      model: "M0",
      available: false,
      n: 0,
      maeC: null,
      rmseC: null,
    };
    data.comparisons[0] = {
      model: "M1",
      referenceModel: "M0",
      available: false,
      n: 0,
      modelMaeC: null,
      referenceMaeC: null,
      deltaMaeC: null,
      reason: "reference_unavailable",
    };
    const component = TestBed.createComponent(EvaluationPanel);
    component.componentRef.setInput("data", data);
    component.detectChanges();
    expect(component.componentInstance.barsComparable()).toBe(true);
    expect(component.componentInstance.rainComparison()?.deltaMaeC).toBe(0);
    expect(component.nativeElement.textContent).toContain("0,00 °C");
    expect(component.nativeElement.textContent).toContain(
      "Referencia no disponible",
    );
  });
});
