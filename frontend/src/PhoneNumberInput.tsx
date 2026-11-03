import { useMemo } from 'react';
import { Grid, Select, TextInput } from '@mantine/core';
import { AsYouType, CountryCode, getCountries, getCountryCallingCode, parsePhoneNumberFromString } from 'libphonenumber-js';

export interface PhoneNumberValue {
  country: CountryCode;
  nationalNumber: string;
}

export function toE164({ country, nationalNumber }: PhoneNumberValue): string | null {
  const parsed = parsePhoneNumberFromString(nationalNumber, country);
  return parsed && parsed.isValid() ? parsed.number : null;
}

function flagEmoji(country: CountryCode): string {
  return String.fromCodePoint(...[...country].map((letter) => 0x1f1e6 + letter.charCodeAt(0) - 65));
}

function useCountryOptions(): { value: string; label: string }[] {
  return useMemo(() => {
    const regionNames = new Intl.DisplayNames(['en'], { type: 'region' });
    return getCountries()
      .map((country) => ({ country, name: regionNames.of(country) ?? country }))
      .sort((a, b) => a.name.localeCompare(b.name))
      .map(({ country, name }) => ({
        value: country,
        label: `${flagEmoji(country)} ${name} (+${getCountryCallingCode(country)})`,
      }));
  }, []);
}

export default function PhoneNumberInput({
  value,
  onChange,
  disabled,
}: {
  value: PhoneNumberValue;
  onChange: (value: PhoneNumberValue) => void;
  disabled: boolean;
}) {
  const countryOptions = useCountryOptions();

  return (
    <Grid>
      <Grid.Col span={{ base: 12, xs: 5 }}>
        <Select
          label="Country"
          data={countryOptions}
          value={value.country}
          searchable
          allowDeselect={false}
          disabled={disabled}
          onChange={(country) => country && onChange({ country: country as CountryCode, nationalNumber: '' })}
        />
      </Grid.Col>
      <Grid.Col span={{ base: 12, xs: 7 }}>
        <TextInput
          label="Phone number"
          type="tel"
          inputMode="tel"
          autoComplete="tel-national"
          value={value.nationalNumber}
          disabled={disabled}
          onChange={(event) => {
            const input = event.currentTarget.value;
            onChange({
              ...value,
              nationalNumber: input.length < value.nationalNumber.length ? input : new AsYouType(value.country).input(input),
            });
          }}
        />
      </Grid.Col>
    </Grid>
  );
}
