import { Alert, Box, List, Stack, Text } from "@mantine/core";
import { FIELD_HELP, HELP_TITLE, PAGE_HELP, type FieldKey, type HelpPage } from "./content";
import { useHelp } from "./useHelp";
import { InfoIcon } from "../components/icons";

/**
 * The "How to use this page" panel (UISpec.md 7.3, Help). It renders nothing while the Help chip
 * is off, so a page looks exactly as it did before help existed.
 *
 * @param props.page - Which page's help to show.
 * @param props.team - True for a team event, to add the team steps.
 * @param props.advanced - True in advanced setup, to add the advanced steps and fields.
 * @returns A light information alert at the top of the page's content, or nothing.
 */
export function HelpPanel({
  page,
  team = false,
  advanced = false,
}: {
  page: HelpPage;
  team?: boolean;
  advanced?: boolean;
}) {
  const on = useHelp();
  if (!on) return null;
  const help = PAGE_HELP[page];
  const steps = [
    ...(team && help.teamReplaceSteps !== undefined ? help.teamReplaceSteps : help.steps),
    ...(team ? (help.teamSteps ?? []) : []),
    ...(advanced
      ? team && help.teamAdvancedSteps !== undefined
        ? help.teamAdvancedSteps
        : (help.advancedSteps ?? [])
      : []),
  ];
  const fields = [...(help.fields ?? []), ...(advanced ? (help.advancedFields ?? []) : [])];
  return (
    <Alert
      variant="light"
      color="blue"
      icon={<InfoIcon />}
      title={HELP_TITLE}
      data-testid="help-panel"
      data-help-page={page}
    >
      <Stack gap="xs">
        <Text size="sm">{help.intro}</Text>
        <List type="ordered" size="sm" spacing={4}>
          {steps.map((step) => (
            <List.Item key={step}>{step}</List.Item>
          ))}
        </List>
        {fields.length > 0 && (
          <Box>
            <Text size="sm" fw={600}>
              What each field means
            </Text>
            <List size="sm" spacing={2}>
              {fields.map((field) => (
                <List.Item key={field.name}>
                  <Text span fw={600} size="sm">
                    {field.name}:
                  </Text>{" "}
                  {field.text}
                </List.Item>
              ))}
            </List>
          </Box>
        )}
      </Stack>
    </Alert>
  );
}

/**
 * The help line under a control that has no `description` prop (a segmented control or slider).
 * Renders nothing while Help is off.
 *
 * @param props.field - Which field's help to show.
 * @returns A small dimmed line, or nothing.
 */
export function FieldNote({ field }: { field: FieldKey }) {
  const on = useHelp();
  if (!on) return null;
  return (
    <Text size="xs" c="dimmed" mb="xs" data-testid="field-help">
      {FIELD_HELP[field]}
    </Text>
  );
}
