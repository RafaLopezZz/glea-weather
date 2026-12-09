import { TestBed } from "@angular/core/testing";
import { describe, expect, it } from "vitest";
import { EvaluationPanel } from "./evaluation";
import { validate } from "./data/validation";
import fixture from "../../../docs/viewer/demo.json";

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
