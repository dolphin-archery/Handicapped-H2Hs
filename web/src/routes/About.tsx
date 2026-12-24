import { Anchor, Button, List, Stack, Text, Title } from "@mantine/core";
import { Link } from "react-router";
import { usePageTitle } from "../components/usePageTitle";

/**
 * About: what the app does, where data is kept, and how to keep it safe (UISpec.md 7.1, 6 rule 7;
 * deploymentConstrains 3, rules 4 and 6).
 *
 * @returns The page.
 */
export function About() {
  usePageTitle("About");
  return (
    <Stack maw={760} gap="md">
      <Title order={1}>About Handicapped H2Hs</Title>
      <Text>
        Handicapped H2Hs runs fair head-to-head archery matches between archers of different skill
        levels and bowstyles. Each pass is won by the archer whose score is better for their own
        Archery GB handicap.
      </Text>
      <Button component={Link} to="/maths" size="md" w="fit-content" data-testid="about-maths-link">
        How it works: the maths explained
      </Button>

      <Title order={2} size="h3">
        What you can do
      </Title>
      <List spacing="xs">
        <List.Item>
          <strong>Round robin.</strong> Everyone shoots against everyone else over several passes,
          with a leaderboard and results for each archer.
        </List.Item>
        <List.Item>
          <strong>Single match.</strong> Two archers (or two teams) shoot one match, scored either
          by <strong>sets</strong> or by a <strong>cumulative</strong> total score. Start a{" "}
          <strong>rematch</strong> with the same handicaps or with handicaps updated from the
          result.
        </List.Item>
        <List.Item>
          <strong>Individuals or teams.</strong> Either mode can be shot by individuals or by teams
          of 2 to 6 archers.
        </List.Item>
        <List.Item>
          <strong>Simple or advanced setup.</strong> Simple picks one standard round for everyone;
          Advanced lets each archer have their own target and adds the handicap-updating options.
        </List.Item>
        <List.Item>
          <strong>Handicap updating.</strong> In the advanced setup, an archer&apos;s handicap can
          be adjusted before each pass towards what their recent shooting implies, so matches stay
          fair as form changes.
        </List.Item>
        <List.Item>
          <strong>Graph view.</strong> The toggle in the top bar shows each pair's score
          distributions as a chart on the match pages.
        </List.Item>
        <List.Item>
          <strong>Help.</strong> The toggle in the top bar adds short instructions and field
          descriptions to the pages that take input.
        </List.Item>
      </List>

      <Title order={2} size="h3">
        Your data stays in this browser
      </Title>
      <List spacing="xs">
        <List.Item>
          Everything you enter is saved in this browser on this device, as you go. Nothing is sent
          to a server: the calculations run on your own device, and there are no accounts, analytics
          or tracking.
        </List.Item>
        <List.Item>
          Events do not move between devices or browsers, and private or incognito windows forget
          them when closed.
        </List.Item>
        <List.Item>
          Browsers can clear saved site data (for example after clearing browsing data, or Safari
          after a long time without a visit).
        </List.Item>
      </List>

      <Title order={2} size="h3">
        Keep a backup
      </Title>
      <Text>
        Use <strong>Download backup</strong> (on the Home page or in an event's menu) to save events
        to a file, especially when an event is complete. <strong>Import backup</strong> on the Home
        page brings them back, on this or another device.
      </Text>

      <Title order={2} size="h3">
        Licence, source and credits
      </Title>
      <Text>
        Copyright © 2026 Alex Williams. This is free software under the{" "}
        <Anchor href="https://www.gnu.org/licenses/agpl-3.0.html" target="_blank" rel="noreferrer">
          GNU Affero General Public License, version 3
        </Anchor>
        , and its{" "}
        <Anchor
          href="https://github.com/dolphin-archery/Handicapped-H2Hs"
          target="_blank"
          rel="noreferrer"
        >
          source code is available on GitHub
        </Anchor>
        . It is provided as is, without any warranty, and without any promise that this website will
        stay available; the author accepts no liability for its use or results. To use the software
        under other terms, for example commercially, ask about a separate licence through the source
        repository. Third-party libraries keep their own licences.
      </Text>

      <Text size="sm" c="dimmed">
        The calculations use the{" "}
        <Anchor
          href="https://github.com/jatkinson1000/archeryutils"
          target="_blank"
          rel="noreferrer"
        >
          archeryutils
        </Anchor>{" "}
        implementation of the Archery GB handicap scheme, running in the browser with Pyodide.
      </Text>
    </Stack>
  );
}
