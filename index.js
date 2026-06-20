const readlineSync = require('readline-sync');

const greetings = [
  'నమస్కారం 😊 నేను మీ వాయిస్ అసిస్టెంట్‌ని.',
  'హాయ్ 😊 నేను మీ వాయిస్ అసిస్టెంట్‌ని.',
];

const askName = () => {
  console.log(greetings[Math.floor(Math.random() * greetings.length)]);
  console.log('ముందుగా మీ పేరు చెప్పగలరా?');
  const name = readlineSync.question('> ').trim();
  return name || 'మిత్రమా';
};

const conversation = (name) => {
  console.log(`ధన్యవాదాలు ${name} గారు 😊 మిమ్మల్ని కలవడం ఆనందంగా ఉంది.`);
  console.log('మీకు ఏమైనా సహాయం కావాలా? నేను మీకు సహాయం చేయడానికి సిద్ధంగా ఉన్నాను.');

  while (true) {
    const input = readlineSync.question('> ').trim();
    if (!input) {
      console.log('క్షమించండి, నేను సరిగ్గా వినలేకపోయాను. మరోసారి చెప్పగలరా?');
      continue;
    }

    const lower = input.toLowerCase();
    if (['ధన్యవాదాలు', 'thanks', 'thank you', 'exit', 'quit', 'bye', 'goodbye'].some(term => lower.includes(term))) {
      console.log(`మీతో మాట్లాడటం చాలా బాగుంది ${name} గారు 😊 మళ్లీ మాట్లాడుకుందాం. ధన్యవాదాలు.`);
      break;
    }

    if (lower.includes('సాయం') || lower.includes('help') || lower.includes('ఏమైనా')) {
      console.log('నేను మీకు వేగంగా, సహాయంగా సహాయం చేస్తాను. దయచేసి మీ సమస్య చెప్పగలరా?');
      continue;
    }

    if (lower.includes('సరే') || lower.includes('ok') || lower.includes('fine')) {
      console.log('అద్భుతం 😊 ఇంకొంచెం సహాయం కావాలా?');
      continue;
    }

    console.log('క్షమించండి, నేను సరిగ్గా వినలేకపోయాను. మరిన్ని వివరాలు చెప్పగలరా?');
  }
};

const name = askName();
conversation(name);
