import { Button, Card, CSSVariablesResolver, MantineColorsTuple, createTheme } from '@mantine/core';

const navy: MantineColorsTuple = [
  '#e9eef4',
  '#cfd9e5',
  '#a3b7cd',
  '#7594b4',
  '#4e769e',
  '#335e8a',
  '#143350',
  '#112b45',
  '#0e2439',
  '#0a1b2c',
];

const gold: MantineColorsTuple = [
  '#f8f1e7',
  '#efe0c9',
  '#e2c69c',
  '#d4aa6e',
  '#c79349',
  '#bd8435',
  '#a6793a',
  '#8d6631',
  '#735428',
  '#5a411f',
];

export const theme = createTheme({
  colors: { navy, gold },
  primaryColor: 'navy',
  primaryShade: 6,
  black: '#191818',
  fontFamily: "'DM Sans', sans-serif",
  headings: {
    fontFamily: "'Playfair Display', serif",
    fontWeight: '600',
  },
  defaultRadius: 'md',
  components: {
    Button: Button.extend({ defaultProps: { radius: 'xl' } }),
    Card: Card.extend({ defaultProps: { radius: 'lg', withBorder: true, padding: 'xl' } }),
  },
});

export const cssVariablesResolver: CSSVariablesResolver = () => ({
  variables: {},
  light: { '--mantine-color-body': '#FCF8F4' },
  dark: {},
});
