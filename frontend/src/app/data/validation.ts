import Ajv2020 from 'ajv/dist/2020';
import addFormats from 'ajv-formats';
import contract from '../../../../docs/viewer/openapi-v1.json';
import storyIndex from '../../../../docs/viewer/story-index.schema.json';
import { Estimate, Estimates, Evaluation, FigureIndex, Predictions, Runs } from './models';

const ajv = new Ajv2020({ allErrors: true });
ajv.addKeyword('components');
addFormats(ajv);
const compile = <T>(name: string) => ajv.compile<T>({
  $ref: `#/components/schemas/${name}`, components: contract.components,
});
const validators = {
  Runs: compile<Runs>('Runs'),
  Predictions: compile<Predictions>('Predictions'),
  Evaluation: compile<Evaluation>('Evaluation'),
  Estimate: compile<Estimate>('Estimate'),
  Estimates: compile<Estimates>('Estimates'),
  // The /figures response is the schema that openapi-v1.json references.
  FigureIndex: ajv.compile<FigureIndex>(storyIndex),
};
interface Responses {
  Runs: Runs; Predictions: Predictions; Evaluation: Evaluation; Estimate: Estimate; Estimates: Estimates; FigureIndex: FigureIndex;
}

export function validate<K extends keyof Responses>(name: K, input: unknown): Responses[K] {
  const validator = validators[name];
  if (!validator(input)) throw new Error(`Invalid ${name} response`);
  // The shared OpenAPI schema has validated the complete response, including nullable fields.
  return input as Responses[K];
}
