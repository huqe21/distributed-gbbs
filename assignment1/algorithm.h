#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <random>

#include "framework/message_passing/message_size.h"
#include "framework/message_passing/node_context.h"

namespace assignment1 {

// Messages
enum class MessageType {
  PRIORITY,   // The sender's random priority for the current phase.
  JOINED_MIS  // The sender has joined the MIS.
};

struct Message {
  MessageType type = MessageType::PRIORITY;

  //the leading priority_bits(n) bits of the sender's random number.
  std::uint64_t priority = 0;
};

// Local vertex state
enum class Status {
  ACTIVE,
  IN_MIS,
  NOT_IN_MIS
};

// Which half of a phase this vertex executes in its next round.
enum class Step : std::uint8_t {
  ANNOUNCE,
  DECIDE
};

struct State {
  Status status = Status::ACTIVE;

  // All vertices start in round 1 and alternate in lockstep, so this local
  // field is enough to know what the messages in the inbox mean.
  Step step = Step::ANNOUNCE;

  // This vertex's private generator: the 64-bit Mersenne Twister of the C++
  // standard library. Seeded in the vertex's first round, because the state
  // is default-constructed and does not know the vertex ID.
  bool rng_seeded = false;
  std::mt19937_64 rng;

  // Priority announced in the current phase, kept for the DECIDE round.
  std::uint64_t priority = 0;
};

// Randomness

// Seed shared by all vertices of one execution. Read once from the
// environment variable MIS_SEED;
std::uint32_t base_seed();

// Number of random bits sent per priority: (c + 3) * ceil(log2 n) with c = 1
inline unsigned priority_bits(size_t n) {
  const size_t wanted = 4 * distributed::vertex_id_bits(n);
  return static_cast<unsigned>(std::min<size_t>(wanted, 64));
}

// Returns the logical number of payload bits of a message.
size_t message_bits(const Message& message, size_t n);

// Called once per active vertex in every synchronous round.
template <class Context>
void algorithm(Context& ctx) {
  State& state = ctx.state();

  if (state.step == Step::ANNOUNCE) {
    // for the previous phase: a neighbor that won
    // sent JOINED_MIS in the round before. In round 1 the inbox is empty.
    for (const auto& envelope : ctx.messages()) {
      if (envelope.payload.type == MessageType::JOINED_MIS) {
        state.status = Status::NOT_IN_MIS;
        ctx.terminate();
        return;
      }
    }

    //choose a random number and send it.
    if (!state.rng_seeded) {
      const std::uint32_t id = static_cast<std::uint32_t>(ctx.id());
      std::seed_seq seq{base_seed(), id};
      state.rng.seed(seq);
      state.rng_seeded = true;
    }

    // state.rng() returns 64 random bits. Keep the leading ones, i.e. the
    // first binary digits of a number in [0, 1). The shift is at most 60
    // because priority_bits() is at least 4.
    state.priority =
        state.rng() >> (64 - priority_bits(ctx.num_nodes()));

    ctx.broadcast(Message{MessageType::PRIORITY, state.priority});

    state.step = Step::DECIDE;
    return;
  }

  // Step::DECIDE. 
  // The inbox holds the priorities of exactly those neighbors that are still
  // active in this phase. Terminated neighbors did not announce, so they do
  // not take part in the comparison. An empty inbox means the vertex wins.
  bool smallest = true;

  for (const auto& envelope : ctx.messages()) {
    if (envelope.payload.type != MessageType::PRIORITY) {
      continue;
    }

    const std::uint64_t other = envelope.payload.priority;

    // Equal priorities are ordered by vertex ID. (priority, id) is a strict
    // total order, so two neighbors can never both win.
    if (other < state.priority ||
        (other == state.priority && envelope.sender < ctx.id())) {
      smallest = false;
      break;
    }
  }

  if (smallest) {
    state.status = Status::IN_MIS;

    // Send before terminating: a terminated vertex may not send.
    ctx.broadcast(Message{MessageType::JOINED_MIS, 0});
    ctx.terminate();
    return;
  }

  state.step = Step::ANNOUNCE;
}

}
