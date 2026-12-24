import { Button, Collapse, Stack, Text, Title } from "@mantine/core";
import { useState } from "react";
import { Tex } from "../maths/Tex";
import { usePageTitle } from "../components/usePageTitle";

/**
 * How it works (`#/maths`, UISpec.md 7.3): a plain-language explanation that is always visible
 * and a full derivation that the reader reveals with a button. The reveal state is not stored.
 *
 * @returns The page.
 */
export function Maths() {
  usePageTitle("How it works");
  const [full, setFull] = useState(false);
  return (
    <Stack maw={760} mx="auto" gap="md">
      <Title order={1}>How it works</Title>
      <Text>
        Each pass is won by the archer who shoots best for their own handicap, not by the higher raw
        score.
      </Text>
      <Button
        variant="default"
        w="fit-content"
        aria-expanded={full}
        aria-controls="full-explanation"
        onClick={() => setFull((value) => !value)}
      >
        {full ? "Hide the full explanation" : "Show the full explanation"}
      </Button>
      <Collapse expanded={full} id="full-explanation">
        <Stack gap="md">
          <Title order={2}>The full explanation</Title>
          <Tex block>{String.raw`\text{percentile}(x) = P(T \le x)`}</Tex>
        </Stack>
      </Collapse>
    </Stack>
  );
}
